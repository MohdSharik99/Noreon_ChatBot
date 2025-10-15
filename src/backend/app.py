from fastapi import FastAPI, File, UploadFile, Body, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from io import BytesIO
from docx import Document
import PyPDF2
import ollama
import uuid

app = FastAPI()

# Cors
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=True,
)

# Constants
MAX_CONTEXT_TOKENS = 16384

# In-memory storage
USER_SESSIONS = {}  # {"user_id": [{"session_id": ..., "doc_context": ..., "chat_history": [...]}, ...]}

# Pydantic model
class ChatRequest(BaseModel):
    prompt: str
    user_id: str

# Document upload endpoint
@app.post("/api/upload")
async def upload_doc(user_id: str = Query(...), file: UploadFile = File(...)):
    content = await file.read()
    filename = file.filename.lower()

    if filename.endswith(".docx"):
        doc = Document(BytesIO(content))
        text = "\n".join([p.text for p in doc.paragraphs])
    elif filename.endswith(".pdf"):
        pdf_reader = PyPDF2.PdfFileReader(BytesIO(content))
        text = "\n".join([page.extract_text() or "" for page in pdf_reader.pages])
    else:
        text = content.decode("utf-8")

    # Initialize first session for user if not exists
    if user_id not in USER_SESSIONS:
        USER_SESSIONS[user_id] = []

    # Create new session
    session_id = str(uuid.uuid4())
    USER_SESSIONS[user_id].append({
        "session_id": session_id,
        "doc_context": text,
        "chat_history": []
    })

    return {
        "message": f"Document '{filename}' uploaded successfully",
        "length": len(text),
        "filetype": filename.split(".")[-1],
        "session_id": session_id
    }

# Chat endpoint
@app.post("/api/chat")
async def chat(data: ChatRequest):
    user_id = data.user_id
    prompt = data.prompt

    if user_id not in USER_SESSIONS or len(USER_SESSIONS[user_id]) == 0:
        # Create a new empty session
        session_id = str(uuid.uuid4())
        USER_SESSIONS[user_id] = [{"session_id": session_id, "doc_context": "", "chat_history": []}]
    else:
        session_id = USER_SESSIONS[user_id][-1]["session_id"]

    session = USER_SESSIONS[user_id][-1]
    chat_history = session["chat_history"]
    doc_context = session["doc_context"]

    # Check if context exceeds max tokens (approx. character count as proxy)
    total_context_length = len(doc_context) + sum(len(m["content"]) for m in chat_history) + len(prompt)
    if total_context_length > MAX_CONTEXT_TOKENS:
        # Start new session
        session_id = str(uuid.uuid4())
        session = {"session_id": session_id, "doc_context": "", "chat_history": []}
        USER_SESSIONS[user_id].append(session)
        chat_history = session["chat_history"]
        doc_context = session["doc_context"]

    # Build messages for Ollama
    messages = [{"role": "system", "content": "You are Noreon, a helpful assistant."}]
    if doc_context:
        messages.append({
            "role": "system",
            "content": (
                f"The user has uploaded a document. Use the following text to help answer their questions. "
                f"If your response is based on the document, please inform the user. \n\nDocument content:\n{doc_context}"
            )
        })
    messages += chat_history
    messages.append({"role": "user", "content": prompt})

    def generate_response():
        full_text = ""
        try:
            for partial in ollama.chat(model="Noreon:latest", messages=messages, stream=True):
                chunk = partial.message.content
                full_text += chunk
                yield chunk

            # Update chat history
            chat_history.append({"role": "user", "content": prompt})
            chat_history.append({"role": "assistant", "content": full_text})

        except Exception as e:
            yield f"Error: {e}"

    return StreamingResponse(generate_response(), media_type="text/plain")
