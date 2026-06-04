from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from db.supabase import supabase
from services.rag import ingest_pdf

router = APIRouter()

@router.post("/upload")
async def upload_document(
    student_name: str = Form(...),
    file: UploadFile = File(...)
):
    # 1. Check if the PDF file is valid
    if not file.filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")
        
    try:
        # Read the file content
        file_bytes = await file.read()
        
        # 2. Check if the student already exists
        student_res = supabase.table("students").select("*").eq("name", student_name).execute()
        
        if student_res.data:
            student = student_res.data[0]
            student_id = student["id"]
        else:
            # Create a new student
            new_student_res = supabase.table("students").insert({
                "name": student_name,
                "streak_days": 0,
                "total_sessions": 0
            }).execute()
            if not new_student_res.data:
                raise HTTPException(status_code=500, detail="Failed to create student record.")
            student = new_student_res.data[0]
            student_id = student["id"]
            
        # 3. Process/Ingest the PDF
        ingest_result = ingest_pdf(file_bytes, file.filename, student_id)
        
        return {
            "success": True,
            "student_id": student_id,
            "student_name": student_name,
            "document_id": ingest_result["document_id"],
            "topics": ingest_result["topics_created"],
            "chunks_count": ingest_result["chunks_count"]
        }
        
    except Exception as e:
        print(f"Error in upload_document: {e}")
        raise HTTPException(status_code=500, detail=str(e))
