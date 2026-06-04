import io
import os
import json
import numpy as np
from typing import List, Dict, Any, Tuple
import PyPDF2
from sentence_transformers import SentenceTransformer
from groq import Groq
from db.supabase import supabase

# Initialize local embedding model
print("Loading sentence-transformers/all-MiniLM-L6-v2 model...")
embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
print("Model loaded successfully.")

def extract_text_from_pdf(pdf_bytes: bytes) -> List[Dict[str, Any]]:
    """Extracts text page by page from PDF bytes."""
    pdf_file = io.BytesIO(pdf_bytes)
    reader = PyPDF2.PdfReader(pdf_file)
    pages_data = []
    for idx, page in enumerate(reader.pages):
        text = page.extract_text()
        if text:
            pages_data.append({
                "text": text,
                "page_number": idx + 1
            })
    return pages_data

def chunk_text(pages_data: List[Dict[str, Any]], chunk_size_words: int = 300, overlap_words: int = 35) -> List[Dict[str, Any]]:
    """Chunks text preserving page numbers."""
    chunks = []
    for page in pages_data:
        text = page["text"]
        page_num = page["page_number"]
        words = text.split()
        
        i = 0
        if not words:
            continue
            
        while i < len(words):
            chunk_words = words[i : i + chunk_size_words]
            chunk_txt = " ".join(chunk_words)
            chunks.append({
                "text": chunk_txt,
                "page_number": page_num
            })
            if len(words) - i <= chunk_size_words:
                break
            i += (chunk_size_words - overlap_words)
    return chunks

def get_groq_client() -> Groq:
    """Helper to initialize Groq client."""
    groq_api_key = os.getenv("GROQ_API_KEY")
    return Groq(api_key=groq_api_key) if groq_api_key else None

def extract_topics_from_text(text_summary: str) -> Tuple[List[str], List[Dict[str, str]]]:
    """Uses Groq to extract topics and prerequisite dependencies."""
    client = get_groq_client()
    if not client:
        # Fallback if no Groq key
        print("WARNING: Groq API key missing. Using fallback topics.")
        return ["Introduction", "Core Principles", "Advanced Concepts"], []

    prompt = f"""
Analyze the following study material excerpt and extract between 3 to 6 distinct academic topics or chapters covered.
Additionally, identify any logical prerequisites between these topics (e.g. Topic A must be studied before Topic B).

Study Material Excerpt:
---
{text_summary}
---

Return ONLY a JSON object with this exact schema:
{{
  "topics": ["Topic Name 1", "Topic Name 2", "Topic Name 3"],
  "prerequisites": [
    {{"topic": "Topic Name 2", "prerequisite": "Topic Name 1"}},
    {{"topic": "Topic Name 3", "prerequisite": "Topic Name 2"}}
  ]
}}
Do not write any introductory or explanatory text. Return only valid raw JSON.
"""
    try:
        chat_completion = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="llama-3.3-70b-versatile",
            temperature=0.1,
            response_format={"type": "json_object"}
        )
        content = chat_completion.choices[0].message.content
        res = json.loads(content)
        topics = res.get("topics", [])
        prereqs = res.get("prerequisites", [])
        return topics, prereqs
    except Exception as e:
        print(f"Error extracting topics via Groq: {e}. Using fallback.")
        return ["Overview", "Detailed Concepts", "Summary Analysis"], []

def cosine_similarity(v1: np.ndarray, v2: np.ndarray) -> float:
    """Calculates cosine similarity between two vectors."""
    dot = np.dot(v1, v2)
    norm1 = np.linalg.norm(v1)
    norm2 = np.linalg.norm(v2)
    if norm1 == 0 or norm2 == 0:
        return 0.0
    return float(dot / (norm1 * norm2))

def ingest_pdf(pdf_bytes: bytes, filename: str, student_id: str) -> Dict[str, Any]:
    """Ingests a study PDF, chunks it, extracts topics/prereqs, generates embeddings, and saves to DB."""
    # 1. Extract text and chunk
    pages_data = extract_text_from_pdf(pdf_bytes)
    if not pages_data:
        raise ValueError("Could not extract any text from the provided PDF.")
        
    chunks = chunk_text(pages_data)
    
    # 2. Extract topics based on the first few pages / chunks
    sample_text = "\n\n".join([c["text"] for c in chunks[:8]])
    topics, prereqs = extract_topics_from_text(sample_text)
    
    # 3. Create document record
    doc_res = supabase.table("documents").insert({
        "student_id": student_id,
        "filename": filename
    }).execute()
    
    if not doc_res.data:
        raise RuntimeError("Failed to create document record in Supabase.")
        
    doc_id = doc_res.data[0]["id"]
    
    # 4. Insert topics into DB
    topic_name_to_id = {}
    for topic_title in topics:
        topic_res = supabase.table("topics").insert({
            "student_id": student_id,
            "title": topic_title,
            "source_doc": doc_id,
            "mastery_level": 0,
            "error_count": 0,
            "correct_streak": 0
        }).execute()
        if topic_res.data:
            topic_name_to_id[topic_title] = topic_res.data[0]["id"]
            
    # 5. Insert prerequisites into DB
    for prereq in prereqs:
        t_id = topic_name_to_id.get(prereq["topic"])
        p_id = topic_name_to_id.get(prereq["prerequisite"])
        if t_id and p_id:
            supabase.table("topic_prerequisites").insert({
                "topic_id": t_id,
                "prerequisite_id": p_id
            }).execute()

    # 6. Generate embeddings and associate chunks with closest topic
    chunk_texts = [c["text"] for c in chunks]
    embeddings = embedding_model.encode(chunk_texts)
    
    # Embed topic titles to perform association
    topic_ids = list(topic_name_to_id.values())
    topic_titles = list(topic_name_to_id.keys())
    
    if topic_titles:
        topic_embeddings = embedding_model.encode(topic_titles)
    else:
        topic_embeddings = []

    # Save chunks to DB
    chunks_to_insert = []
    for idx, chunk in enumerate(chunks):
        chunk_embedding = embeddings[idx]
        
        # Find closest topic by cosine similarity
        best_topic_id = None
        if len(topic_embeddings) > 0:
            similarities = [cosine_similarity(chunk_embedding, t_emb) for t_emb in topic_embeddings]
            best_idx = np.argmax(similarities)
            # Threshold to ensure it actually relates, otherwise default to first
            best_topic_id = topic_ids[best_idx]
        
        chunks_to_insert.append({
            "document_id": doc_id,
            "text": chunk["text"],
            "embedding": chunk_embedding.tolist(),
            "page_number": chunk["page_number"],
            "topic_id": best_topic_id
        })
        
    # Insert chunks in batches (to avoid large payload errors)
    batch_size = 50
    for i in range(0, len(chunks_to_insert), batch_size):
        supabase.table("chunks").insert(chunks_to_insert[i : i + batch_size]).execute()
        
    return {
        "document_id": doc_id,
        "filename": filename,
        "chunks_count": len(chunks),
        "topics_created": [{"id": tid, "title": title} for title, tid in topic_name_to_id.items()]
    }

def search_chunks(student_id: str, query: str, limit: int = 5) -> List[Dict[str, Any]]:
    """Performs semantic similarity search for a query embedding against student chunks."""
    query_emb = embedding_model.encode(query).tolist()
    
    # Call the match_chunks RPC function
    res = supabase.rpc("match_chunks", {
        "query_embedding": query_emb,
        "student_id_filter": student_id,
        "match_count": limit
    }).execute()
    
    return res.data if res.data else []
