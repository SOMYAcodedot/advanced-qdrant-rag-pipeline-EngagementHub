
# import os
# import json
# import uuid
# import base64
# import subprocess
# import logging
# import fitz  # PyMuPDF


# from io import BytesIO
# from PIL import Image
# from langchain_text_splitters import RecursiveCharacterTextSplitter
# from openai import AzureOpenAI
# from azure.storage.blob import BlobServiceClient
# from dotenv import load_dotenv

# from qdrant_client import QdrantClient
# from qdrant_client.models import Distance, VectorParams, PointStruct, Filter, FieldCondition, MatchValue
# from sentence_transformers import SentenceTransformer
# import os


# # ======================================================
# # CONFIGURATION
# # ======================================================
# load_dotenv()
# logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# AZURE_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
# AZURE_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
# AZURE_DEPLOYMENT = os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o-mini")
# STORAGE_CONNECTION_STRING = os.getenv("AzureWebJobsStorage")
# SOURCE_CONTAINER = "spaceoffiles"


# client = AzureOpenAI(
#     api_key=AZURE_API_KEY,
#     azure_endpoint=AZURE_ENDPOINT,
#     api_version="2024-02-15-preview"
# )

# text_splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
#     model_name="text-embedding-ada-002",
#     chunk_size=1000,
#     chunk_overlap=150
# )

# IMAGE_STORE = {}


# # ======================================================
# # HELPER FUNCTIONS
# # ======================================================
# def find_soffice():
#     import shutil
#     import platform
#     path = shutil.which("soffice")
#     if path: return path
#     if platform.system() == "Windows":
#         candidates = [
#             r"C:\Program Files\LibreOffice\program\soffice.exe",
#             r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"
#         ]
#         for c in candidates:
#             if os.path.exists(c): return c
#     raise FileNotFoundError("LibreOffice not found. Please install it.")


# def convert_to_pdf_libreoffice(input_path, output_dir):
#     soffice = find_soffice()
#     cmd = [soffice, "--headless", "--convert-to", "pdf", "--outdir", output_dir, input_path]
#     subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
#     base = os.path.splitext(os.path.basename(input_path))[0]
#     return os.path.join(output_dir, f"{base}.pdf")


# def encode_pil_to_base64(pil_img):
#     buf = BytesIO()
#     pil_img.save(buf, format="JPEG", quality=85)
#     return base64.b64encode(buf.getvalue()).decode("utf-8")


# def encode_pixmap_to_base64(pix):
#     # Convert PyMuPDF Pixmap to PIL Image
#     try:
#         img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
#     except:
#         # Fallback if alpha channel exists
#         img = Image.frombytes("RGBA", [pix.width, pix.height], pix.samples).convert("RGB")
#     return encode_pil_to_base64(img)



# def is_significant_image(pix, min_width=100, min_height=100):
#     return pix.width >= min_width and pix.height >= min_height


# # --- AI FUNCTIONS ---

# def analyze_image_with_gpt(base64_img):
#     try:
#         response = client.chat.completions.create(
#             model=AZURE_DEPLOYMENT,
#             messages=[
#                 {"role": "user", "content": [
#                     {"type": "text", "text": "Describe this image in detail for RAG context. Capture data points."},
#                     {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64_img}"}}
#                 ]}
#             ],
#             max_tokens=500
#         )
#         return response.choices[0].message.content
#     except Exception:
#         return ""


# def summarize_text(text, is_global=False):
#     try:
#         if is_global:
#             system_prompt = "You are an expert analyst. Create a comprehensive 3-5 sentence summary of the document based on the provided chunk summaries."
#         else:
#             system_prompt = "Summarize the following text segment in 1 concise sentence."

#         response = client.chat.completions.create(
#             model=AZURE_DEPLOYMENT,
#             messages=[
#                 {"role": "system", "content": system_prompt},
#                 {"role": "user", "content": text[:15000]}
#             ],
#             max_tokens=300 if is_global else 100
#         )
#         return response.choices[0].message.content
#     except Exception:
#         return "Summary unavailable."


# # ======================================================
# # PROCESSING LOGIC (PPT) - UPDATED TO USE PYMUPDF
# # ======================================================
# def process_ppt(file_path, temp_dir):
#     # 1. Convert PPT -> PDF
#     pdf_path = convert_to_pdf_libreoffice(file_path, temp_dir)

#     file_uuid = str(uuid.uuid4())
#     filename = os.path.basename(file_path)

#     temp_chunks = []
#     chunk_summaries = []

#     # 2. Open PDF with PyMuPDF (No Poppler needed)
#     doc = fitz.open(pdf_path)

#     # --- PASS 1: Generate Content & Chunk Summaries ---
#     for i, page in enumerate(doc):
#         page_num = i + 1

#         # Render page to image (Matrix(2,2) = 2x Zoom = Higher Resolution)
#         pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
#         b64 = encode_pixmap_to_base64(pix)

#         # Analyze with GPT
#         desc = analyze_image_with_gpt(b64)

#         # Create chunk summary
#         c_summary = summarize_text(desc, is_global=False)
#         chunk_summaries.append(f"Slide {page_num}: {c_summary}")

#         temp_chunks.append({
#             "id": str(uuid.uuid4()),
#             "file_uuid": file_uuid,
#             "filename": filename,
#             "page_number": page_num,
#             "chunk_number": page_num,
#             "image": [b64],
#             "content": desc
#         })

#     doc.close()

#     # --- AGGREGATION: Generate Global Summary ---
#     logging.info("📝 Synthesizing Global Summary from slides...")
#     concat_summary = "\n".join(chunk_summaries)
#     global_summary = summarize_text(concat_summary, is_global=True)

#     # --- PASS 2: Inject Global Summary ---
#     final_chunks = []
#     for chunk in temp_chunks:
#         chunk['chunk_summary'] = chunk_summaries[chunk['chunk_number'] - 1]
#         chunk['file_summary'] = global_summary
#         final_chunks.append(chunk)

#     if os.path.exists(pdf_path): os.remove(pdf_path)
#     return final_chunks


# # ======================================================
# # PROCESSING LOGIC (PDF/WORD)
# # ======================================================
# def extract_pdf_offsets(pdf_path):
#     doc = fitz.open(pdf_path)
#     full_text = ""
#     page_map = []
#     curr_idx = 0

#     for page_num, page in enumerate(doc):
#         page_content = ""
#         blocks = page.get_text("dict")["blocks"]
#         blocks.sort(key=lambda b: (b["bbox"][1], b["bbox"][0]))

#         for block in blocks:
#             if block["type"] == 0:
#                 for line in block["lines"]:
#                     for span in line["spans"]:
#                         page_content += span["text"] + " "
#                 page_content += "\n"
#             elif block["type"] == 1:
#                 pix = fitz.Pixmap(block["image"])
#                 if is_significant_image(pix):
#                     b64 = encode_pixmap_to_base64(pix)
#                     desc = analyze_image_with_gpt(b64)
#                     if desc:
#                         img_id = str(uuid.uuid4())
#                         IMAGE_STORE[img_id] = b64
#                         page_content += f"\n[IMG_REF:{img_id}]\nDescription: {desc}\n"

#         start = curr_idx
#         end = start + len(page_content)
#         page_map.append({"page": page_num + 1, "start": start, "end": end})
#         full_text += page_content
#         curr_idx = end

#     doc.close()
#     return full_text, page_map


# def process_pdf_or_word(file_path, temp_dir, is_word=False):
#     pdf_path = file_path
#     if is_word:
#         pdf_path = convert_to_pdf_libreoffice(file_path, temp_dir)

#     full_text, page_map = extract_pdf_offsets(pdf_path)
#     text_chunks = text_splitter.split_text(full_text)

#     file_uuid = str(uuid.uuid4())
#     filename = os.path.basename(file_path)
#     cursor = 0
#     import re

#     temp_chunks = []
#     chunk_summaries = []

#     logging.info(f"⏳ Processing {len(text_chunks)} chunks (Pass 1)...")

#     # --- PASS 1: Build Chunks & Chunk Summaries ---
#     for i, txt in enumerate(text_chunks):
#         start_idx = full_text.find(txt, cursor)
#         if start_idx == -1: start_idx = cursor
#         end_idx = start_idx + len(txt)
#         cursor = start_idx + 1

#         pages_covered = []
#         for m in page_map:
#             if start_idx < m["end"] and end_idx > m["start"]:
#                 pages_covered.append(m["page"])
#         primary_page = pages_covered[0] if pages_covered else 1

#         imgs = []
#         matches = re.findall(r"\[IMG_REF:([a-f0-9\-]+)\]", txt)
#         for mid in matches:
#             if mid in IMAGE_STORE: imgs.append(IMAGE_STORE[mid])

#         c_summary = summarize_text(txt, is_global=False)
#         chunk_summaries.append(c_summary)

#         temp_chunks.append({
#             "id": str(uuid.uuid4()),
#             "file_uuid": file_uuid,
#             "filename": filename,
#             "page_number": primary_page,
#             "pages_covered": pages_covered,
#             "chunk_number": i + 1,
#             "image": imgs,
#             "content": txt,
#             "chunk_summary": c_summary
#         })

#     # --- AGGREGATION: Global Summary ---
#     logging.info("📝 Synthesizing Global Summary...")
#     concat_summary = " ".join(chunk_summaries)
#     global_summary = summarize_text(concat_summary, is_global=True)

#     # --- PASS 2: Inject Global Summary ---
#     final_results = []
#     for chunk in temp_chunks:
#         chunk['file_summary'] = global_summary
#         final_results.append(chunk)

#     IMAGE_STORE.clear()
#     if is_word and os.path.exists(pdf_path):
#         os.remove(pdf_path)
#     return final_results


# # ======================================================
# # MAIN EXECUTION
# # ======================================================
# def run_batch_process():
#     blob_service = BlobServiceClient.from_connection_string(STORAGE_CONNECTION_STRING)
#     source_container = blob_service.get_container_client(SOURCE_CONTAINER)

#     temp_dir = "temp_batch_files"
#     if not os.path.exists(temp_dir): os.makedirs(temp_dir)

#     logging.info(f"🚀 Starting Batch Process...")

#     # include=['metadata'] allows us to see the 'processed' tag immediately
#     for blob in source_container.list_blobs(include=['metadata']):
#         blob_name = blob.name
#         if blob_name.endswith("/"): continue

#         # --- SIMPLE SKIP LOGIC ---
#         metadata = blob.metadata if blob.metadata else {}
#         if metadata.get('processed') == 'yes':
#             logging.info(f"⏭️ Skipping: {blob_name} (Already marked as yes)")
#             continue

#         logging.info(f"⬇️ Downloading: {blob_name}")
#         local_path = os.path.join(temp_dir, os.path.basename(blob_name))
#         source_blob_client = source_container.get_blob_client(blob_name)

#         try:
#             with open(local_path, "wb") as f:
#                 f.write(source_blob_client.download_blob().readall())

#             # --- PATH PARSING ---
#             parts = blob_name.split('/')
#             if len(parts) >= 3:
#                 client_name, stage_name = parts[0], parts[1]
#                 clean_filename = os.path.splitext(parts[-1])[0]
#             elif len(parts) == 2:
#                 client_name, stage_name = parts[0], "General"
#                 clean_filename = os.path.splitext(parts[1])[0]
#             else:
#                 client_name, stage_name = "UnknownClient", "General"
#                 clean_filename = os.path.splitext(parts[0])[0]

#             ext = os.path.splitext(blob_name)[1].lower()
#             chunks = []

#             # --- CHUNKING ---
#             if ext in [".ppt", ".pptx"]:
#                 chunks = process_ppt(local_path, temp_dir)
#             elif ext == ".pdf":
#                 chunks = process_pdf_or_word(local_path, temp_dir, is_word=False)
#             elif ext in [".doc", ".docx"]:
#                 chunks = process_pdf_or_word(local_path, temp_dir, is_word=True)
#             else:
#                 continue

#             logging.info(f"⬆️ Storing {len(chunks)} chunks to Qdrant...")
#             for chunk in chunks:
#                 chunk['client'] = client_name
#                 chunk['stage'] = stage_name
#                 store_chunk_to_qdrant(chunk)


#             # --- MARK AS DONE ---
#             # This is the "stamp". Once this is set, the script will skip this file next time.
#             source_blob_client.set_blob_metadata(metadata={"processed": "yes"})
#             logging.info(f"🏁 {len(chunks)} chunks stored to Qdrant (client: {client_name}, stage: {stage_name}).")


#         except Exception as e:
#             logging.error(f"❌ Error processing {blob_name}: {e}")
#         finally:
#             if os.path.exists(local_path): os.remove(local_path)
#             logging.info("🏁 All done. Chunks → Qdrant.")




# # ======================================================
# # QDRANT INTEGRATION 
# # ======================================================


# # Initialize clients
# qdrant_client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY)
# model = SentenceTransformer(EMBEDDING_MODEL)

# # Create collection on first run
# qdrant_client.recreate_collection(
#     collection_name=COLLECTION_NAME,
#     vectors_config=VectorParams(size=384, distance=Distance.COSINE)
# )

# def store_chunk_to_qdrant(chunk):
#     """Store single chunk with embedding to Qdrant - CALL THIS in your main loop"""
#     embedding = model.encode(chunk['content']).tolist()
    
#     point = PointStruct(
#         id=chunk['id'],
#         vector=embedding,
#         payload={
#             "client": chunk['client'],
#             "stage": chunk['stage'],
#             "file_uuid": chunk['file_uuid'],
#             "filename": chunk['filename'],
#             "page_number": chunk['page_number'],
#             "content": chunk['content'],
#             "chunk_summary": chunk.get('chunk_summary', ''),
#             "file_summary": chunk.get('file_summary', ''),
#             "image": chunk.get('image', [])
#         }
#     )
#     qdrant_client.upsert(COLLECTION_NAME, [point])

# def rag_search(query, client_name, stage_name, limit=5):
#     """Semantic search with client/stage metadata filtering"""
#     query_embedding = model.encode(query).tolist()
    
#     filter_payload = Filter(
#         must=[
#             FieldCondition(key="client", match=MatchValue(value=client_name)),
#             FieldCondition(key="stage", match=MatchValue(value=stage_name))
#         ]
#     )
    
#     hits = qdrant_client.search(
#         collection_name=COLLECTION_NAME,
#         query_vector=query_embedding,
#         query_filter=filter_payload,
#         limit=limit
#     )
    
#     return [hit.payload for hit in hits]


# if __name__ == "__main__":
#     run_batch_process()

























# import os
# import uuid
# import base64
# import subprocess
# import logging
# import shutil
# import re
# from io import BytesIO
# from PIL import Image

# # Azure & AI
# from dotenv import load_dotenv
# from openai import AzureOpenAI
# from azure.storage.blob import BlobServiceClient
# from langchain_text_splitters import RecursiveCharacterTextSplitter

# # Vector DB & Embeddings
# from qdrant_client import QdrantClient
# from qdrant_client.models import Distance, VectorParams, PointStruct, Filter, FieldCondition, MatchValue
# from sentence_transformers import SentenceTransformer
# import fitz  # PyMuPDF



# # ======================================================
# # 1. CONFIGURATION
# # ======================================================
# load_dotenv()
# logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# # Azure OpenAI Config
# AZURE_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
# AZURE_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
# AZURE_DEPLOYMENT = os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o-mini")

# # Azure Storage Config
# STORAGE_CONNECTION_STRING = os.getenv("AzureWebJobsStorage")
# SOURCE_CONTAINER = os.getenv("Source_container")

# # Qdrant Config
# QDRANT_URL = os.getenv("QDRANT_URL")
# QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
# COLLECTION_NAME = os.getenv("Collection_name")
# EMBEDDING_MODEL_NAME = os.getenv("embed_model")  # 384 dimensions



# # ======================================================
# # 2. INITIALIZE CLIENTS
# # ======================================================

# # Check critical env vars
# if not AZURE_API_KEY or not STORAGE_CONNECTION_STRING:
#     logging.error("❌ Missing Azure configuration in .env")
#     exit(1)

# # Azure OpenAI Client
# aoai_client = AzureOpenAI(
#     api_key=AZURE_API_KEY,
#     azure_endpoint=AZURE_ENDPOINT,
#     api_version="2024-02-15-preview"
# )

# # Text Splitter
# text_splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
#     model_name="text-embedding-ada-002", # Used only for token counting logic
#     chunk_size=1000,
#     chunk_overlap=150
# )

# # Embedding Model (Local)
# logging.info("⏳ Loading Embedding Model...")
# embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)

# # Qdrant Client
# qdrant_client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY)

# # Global Image Store for PDF processing
# IMAGE_STORE = {}



# # ======================================================
# # 3. HELPER FUNCTIONS
# # ======================================================

# def setup_qdrant():
#     """Ensures Qdrant collection exists."""
#     try:
#         if not qdrant_client.collection_exists(collection_name=COLLECTION_NAME):
#             logging.info(f"🆕 Creating Qdrant collection: {COLLECTION_NAME}")
#             qdrant_client.create_collection(
#                 collection_name=COLLECTION_NAME,
#                 vectors_config=VectorParams(size=1536, distance=Distance.COSINE)
#             )
#         else:
#             logging.info(f"✅ Qdrant collection {COLLECTION_NAME} exists.")
#     except Exception as e:
#         logging.error(f"❌ Failed to connect/create Qdrant collection: {e}")

# def find_soffice():
#     path = shutil.which("soffice")
#     if path: return path
#     import platform
#     if platform.system() == "Windows":
#         candidates = [
#             r"C:\Program Files\LibreOffice\program\soffice.exe",
#             r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"
#         ]
#         for c in candidates:
#             if os.path.exists(c): return c
#     raise FileNotFoundError("LibreOffice not found. Please install it/add to PATH.")

# def convert_to_pdf_libreoffice(input_path, output_dir):
#     soffice = find_soffice()
#     # Windows requires proper quoting for paths
#     cmd = [soffice, "--headless", "--convert-to", "pdf", "--outdir", output_dir, input_path]
#     subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
#     base = os.path.splitext(os.path.basename(input_path))[0]
#     return os.path.join(output_dir, f"{base}.pdf")

# def encode_pil_to_base64(pil_img):
#     buf = BytesIO()
#     pil_img.save(buf, format="JPEG", quality=85)
#     return base64.b64encode(buf.getvalue()).decode("utf-8")

# def encode_pixmap_to_base64(pix):
#     try:
#         img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
#     except:
#         img = Image.frombytes("RGBA", [pix.width, pix.height], pix.samples).convert("RGB")
#     return encode_pil_to_base64(img)

# def is_significant_image(pix, min_width=100, min_height=100):
#     return pix.width >= min_width and pix.height >= min_height



# # --- AI FUNCTIONS ---

# def analyze_image_with_gpt(base64_img):
#     try:
#         response = aoai_client.chat.completions.create(
#             model=AZURE_DEPLOYMENT,
#             messages=[
#                 {"role": "user", "content": [
#                     {"type": "text", "text": "Describe this image in detail for RAG context. Capture data points."},
#                     {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64_img}"}}
#                 ]}
#             ],
#             max_tokens=500
#         )
#         return response.choices[0].message.content
#     except Exception as e:
#         logging.warning(f"⚠️ Image analysis failed: {e}")
#         return ""

# def summarize_text(text, is_global=False):
#     try:
#         if is_global:
#             system_prompt = "You are an expert analyst. Create a comprehensive 3-5 sentence summary of the document based on the provided chunk summaries."
#             max_tok = 300
#         else:
#             system_prompt = "Summarize the following text segment in 1 concise sentence."
#             max_tok = 100

#         response = aoai_client.chat.completions.create(
#             model=AZURE_DEPLOYMENT,
#             messages=[
#                 {"role": "system", "content": system_prompt},
#                 {"role": "user", "content": text[:15000]} # Truncate to avoid context errors
#             ],
#             max_tokens=max_tok
#         )
#         return response.choices[0].message.content
#     except Exception as e:
#         logging.warning(f"⚠️ Summary failed: {e}")
#         return "Summary unavailable."



# # ======================================================
# # 4. FILE PROCESSING LOGIC
# # ======================================================

# def process_ppt(file_path, temp_dir):
#     # 1. Convert PPT -> PDF
#     pdf_path = convert_to_pdf_libreoffice(file_path, temp_dir)
#     file_uuid = str(uuid.uuid4())
#     filename = os.path.basename(file_path)

#     temp_chunks = []
#     chunk_summaries = []

#     doc = fitz.open(pdf_path)

#     # --- PASS 1: Content & Chunk Summaries ---
#     for i, page in enumerate(doc):
#         page_num = i + 1
#         pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
#         b64 = encode_pixmap_to_base64(pix)
        
#         desc = analyze_image_with_gpt(b64)
#         if not desc: desc = "Slide content unavailable."
        
#         c_summary = summarize_text(desc, is_global=False)
#         chunk_summaries.append(f"Slide {page_num}: {c_summary}")

#         temp_chunks.append({
#             "id": str(uuid.uuid4()),
#             "file_uuid": file_uuid,
#             "filename": filename,
#             "page_number": page_num,
#             "chunk_number": page_num,
#             "image": [b64],
#             "content": desc
#         })

#     doc.close()

#     # --- AGGREGATION: Global Summary ---
#     logging.info("📝 Synthesizing Global Summary from slides...")
#     concat_summary = "\n".join(chunk_summaries)
#     global_summary = summarize_text(concat_summary, is_global=True)

#     # --- PASS 2: Inject Global Summary ---
#     final_chunks = []
#     for chunk in temp_chunks:
#         chunk['chunk_summary'] = chunk_summaries[chunk['chunk_number'] - 1]
#         chunk['file_summary'] = global_summary
#         final_chunks.append(chunk)

#     if os.path.exists(pdf_path): os.remove(pdf_path)
#     return final_chunks


# def extract_pdf_offsets(pdf_path):
#     doc = fitz.open(pdf_path)
#     full_text = ""
#     page_map = []
#     curr_idx = 0

#     for page_num, page in enumerate(doc):
#         page_content = ""
#         blocks = page.get_text("dict")["blocks"]
#         blocks.sort(key=lambda b: (b["bbox"][1], b["bbox"][0]))

#         for block in blocks:
#             if block["type"] == 0: # Text
#                 for line in block["lines"]:
#                     for span in line["spans"]:
#                         page_content += span["text"] + " "
#                 page_content += "\n"
#             elif block["type"] == 1: # Image
#                 pix = fitz.Pixmap(block["image"])
#                 if is_significant_image(pix):
#                     b64 = encode_pixmap_to_base64(pix)
#                     desc = analyze_image_with_gpt(b64)
#                     if desc:
#                         img_id = str(uuid.uuid4())
#                         IMAGE_STORE[img_id] = b64
#                         page_content += f"\n[IMG_REF:{img_id}]\nDescription: {desc}\n"

#         start = curr_idx
#         end = start + len(page_content)
#         page_map.append({"page": page_num + 1, "start": start, "end": end})
#         full_text += page_content
#         curr_idx = end

#     doc.close()
#     return full_text, page_map


# def process_pdf_or_word(file_path, temp_dir, is_word=False):
#     pdf_path = file_path
#     if is_word:
#         pdf_path = convert_to_pdf_libreoffice(file_path, temp_dir)

#     full_text, page_map = extract_pdf_offsets(pdf_path)
#     text_chunks = text_splitter.split_text(full_text)

#     file_uuid = str(uuid.uuid4())
#     filename = os.path.basename(file_path)
#     cursor = 0

#     temp_chunks = []
#     chunk_summaries = []

#     logging.info(f"⏳ Processing {len(text_chunks)} chunks (Pass 1)...")

#     # --- PASS 1: Build Chunks ---
#     for i, txt in enumerate(text_chunks):
#         # Find rough page mapping
#         start_idx = full_text.find(txt, cursor)
#         if start_idx == -1: start_idx = cursor
#         end_idx = start_idx + len(txt)
#         cursor = start_idx + 1 # Move cursor forward

#         pages_covered = []
#         for m in page_map:
#             if start_idx < m["end"] and end_idx > m["start"]:
#                 pages_covered.append(m["page"])
#         primary_page = pages_covered[0] if pages_covered else 1

#         # Extract Images refs
#         imgs = []
#         matches = re.findall(r"\[IMG_REF:([a-f0-9\-]+)\]", txt)
#         for mid in matches:
#             if mid in IMAGE_STORE: imgs.append(IMAGE_STORE[mid])

#         c_summary = summarize_text(txt, is_global=False)
#         chunk_summaries.append(c_summary)

#         temp_chunks.append({
#             "id": str(uuid.uuid4()),
#             "file_uuid": file_uuid,
#             "filename": filename,
#             "page_number": primary_page,
#             "pages_covered": pages_covered,
#             "chunk_number": i + 1,
#             "image": imgs,
#             "content": txt,
#             "chunk_summary": c_summary
#         })

#     # --- AGGREGATION: Global Summary ---
#     logging.info("📝 Synthesizing Global Summary...")
#     concat_summary = " ".join(chunk_summaries)
#     global_summary = summarize_text(concat_summary, is_global=True)

#     # --- PASS 2: Inject Global Summary ---
#     final_results = []
#     for chunk in temp_chunks:
#         chunk['file_summary'] = global_summary
#         final_results.append(chunk)

#     IMAGE_STORE.clear()
#     if is_word and os.path.exists(pdf_path):
#         os.remove(pdf_path)
#     return final_results



# # ======================================================
# # 5. QDRANT STORAGE LOGIC
# # ======================================================

# def store_chunks_batch(chunks, client_name, stage_name):
#     """Encodes and upserts a list of chunks to Qdrant."""
#     if not chunks:
#         return

#     points = []
#     logging.info(f"🧠 Generating embeddings for {len(chunks)} chunks...")
    
#     # 1. Generate Embeddings (Batch encode is faster)
#     texts = [c['content'] for c in chunks]
#     embeddings = embedding_model.encode(texts).tolist()

#     # 2. Construct Qdrant Points
#     for i, chunk in enumerate(chunks):
#         payload = {
#             "client": client_name,
#             "stage": stage_name,
#             "file_uuid": chunk['file_uuid'],
#             "filename": chunk['filename'],
#             "page_number": chunk['page_number'],
#             "content": chunk['content'],
#             "chunk_summary": chunk.get('chunk_summary', ''),
#             "file_summary": chunk.get('file_summary', ''),
#             # Warning: Storing base64 images in metadata is heavy. 
#             # Ideally store URL, but keeping per your logic:
#             "image": chunk.get('image', []) 
#         }

#         points.append(PointStruct(
#             id=chunk['id'],
#             vector=embeddings[i],
#             payload=payload
#         ))

#     # 3. Upsert
#     logging.info(f"⬆️ Uploading {len(points)} points to Qdrant...")
#     qdrant_client.upsert(
#         collection_name=COLLECTION_NAME,
#         points=points
#     )



# # ======================================================
# # 6. MAIN EXECUTION LOOP
# # ======================================================

# def run_batch_process():
#     setup_qdrant()

#     blob_service = BlobServiceClient.from_connection_string(STORAGE_CONNECTION_STRING)
#     source_container = blob_service.get_container_client(SOURCE_CONTAINER)

#     temp_dir = "temp_batch_files"
#     if not os.path.exists(temp_dir): os.makedirs(temp_dir)

#     logging.info(f"🚀 Starting Batch Process...")

#     blobs = source_container.list_blobs(include=['metadata'])
    
#     for blob in blobs:
#         blob_name = blob.name
#         if blob_name.endswith("/"): continue

#         # --- SKIP LOGIC ---
#         metadata = blob.metadata if blob.metadata else {}
#         if metadata.get('processed') == 'yes':
#             logging.info(f"⏭️ Skipping: {blob_name} (Already processed)")
#             continue

#         logging.info(f"⬇️ Downloading: {blob_name}")
#         local_path = os.path.join(temp_dir, os.path.basename(blob_name))
#         source_blob_client = source_container.get_blob_client(blob_name)

#         try:
#             with open(local_path, "wb") as f:
#                 f.write(source_blob_client.download_blob().readall())

#             # --- PATH PARSING for Metadata ---
#             parts = blob_name.split('/')
#             if len(parts) >= 3:
#                 client_name, stage_name = parts[0], parts[1]
#             elif len(parts) == 2:
#                 client_name, stage_name = parts[0], "General"
#             else:
#                 client_name, stage_name = "UnknownClient", "General"

#             ext = os.path.splitext(blob_name)[1].lower()
#             chunks = []

#             # --- CHUNKING ---
#             if ext in [".ppt", ".pptx"]:
#                 chunks = process_ppt(local_path, temp_dir)
#             elif ext == ".pdf":
#                 chunks = process_pdf_or_word(local_path, temp_dir, is_word=False)
#             elif ext in [".doc", ".docx"]:
#                 chunks = process_pdf_or_word(local_path, temp_dir, is_word=True)
#             else:
#                 logging.warning(f"⚠️ Unsupported format: {ext}")
#                 os.remove(local_path)
#                 continue

#             # --- STORE TO QDRANT ---
#             store_chunks_batch(chunks, client_name, stage_name)

#             # --- MARK AS DONE ---
#             source_blob_client.set_blob_metadata(metadata={"processed": "yes"})
#             logging.info(f"✅ Finished: {blob_name}")

#         except Exception as e:
#             logging.error(f"❌ Error processing {blob_name}: {e}")
#             # Optional: Move to an 'error' folder or tag as error
#         finally:
#             if os.path.exists(local_path): os.remove(local_path)

#     logging.info("🏁 All done. Batch processing complete.")

# if __name__ == "__main__":
#     run_batch_process()














# new embedding model (text-embedding-ada-002)



# import os
# import uuid
# import base64
# import subprocess
# import logging
# import shutil
# import re
# from io import BytesIO
# from PIL import Image

# # Azure & AI
# from dotenv import load_dotenv
# from openai import AzureOpenAI
# from azure.storage.blob import BlobServiceClient
# from langchain_text_splitters import RecursiveCharacterTextSplitter

# # Vector DB & Embeddings
# from qdrant_client import QdrantClient
# from qdrant_client.models import Distance, VectorParams, PointStruct, Filter, FieldCondition, MatchValue
# import fitz  # PyMuPDF



# # ======================================================
# # 1. CONFIGURATION
# # ======================================================
# load_dotenv()
# logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# # Azure OpenAI Config
# AZURE_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
# AZURE_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
# AZURE_DEPLOYMENT = os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o-mini")

# # Azure Storage Config
# STORAGE_CONNECTION_STRING = os.getenv("AzureWebJobsStorage")
# SOURCE_CONTAINER = os.getenv("Source_container")

# # Qdrant Config
# QDRANT_URL = os.getenv("QDRANT_URL")
# QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
# COLLECTION_NAME = os.getenv("Collection_name")
# EMBEDDING_MODEL_NAME = os.getenv("embed_model")  # 384 dimensions



# # ======================================================
# # 2. INITIALIZE CLIENTS
# # ======================================================

# # Check critical env vars
# if not AZURE_API_KEY or not STORAGE_CONNECTION_STRING:
#     logging.error("❌ Missing Azure configuration in .env")
#     exit(1)

# # Azure OpenAI Client
# aoai_client = AzureOpenAI(
#     api_key=AZURE_API_KEY,
#     azure_endpoint=AZURE_ENDPOINT,
#     api_version="2024-02-15-preview"
# )

# # Text Splitter
# text_splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
#     model_name="text-embedding-ada-002", # Used only for token counting logic
#     chunk_size=1000,
#     chunk_overlap=150
# )



# # Qdrant Client
# qdrant_client = QdrantClient(
#     url=QDRANT_URL,
#     api_key=QDRANT_API_KEY,
#     timeout=60
# )


# # Global Image Store for PDF processing
# IMAGE_STORE = {}



# # ======================================================
# # 3. HELPER FUNCTIONS
# # ======================================================

# def setup_qdrant():
#     """Ensures Qdrant collection exists."""
#     try:
#         if not qdrant_client.collection_exists(collection_name=COLLECTION_NAME):
#             logging.info(f"🆕 Creating Qdrant collection: {COLLECTION_NAME}")
#             qdrant_client.create_collection(
#                 collection_name=COLLECTION_NAME,
#                 vectors_config=VectorParams(size=1536, distance=Distance.COSINE)
#             )
#         else:
#             logging.info(f"✅ Qdrant collection {COLLECTION_NAME} exists.")
#     except Exception as e:
#         logging.error(f"❌ Failed to connect/create Qdrant collection: {e}")

# def find_soffice():
#     path = shutil.which("soffice")
#     if path: return path
#     import platform
#     if platform.system() == "Windows":
#         candidates = [
#             r"C:\Program Files\LibreOffice\program\soffice.exe",
#             r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"
#         ]
#         for c in candidates:
#             if os.path.exists(c): return c
#     raise FileNotFoundError("LibreOffice not found. Please install it/add to PATH.")

# def convert_to_pdf_libreoffice(input_path, output_dir):
#     soffice = find_soffice()
#     # Windows requires proper quoting for paths
#     cmd = [soffice, "--headless", "--convert-to", "pdf", "--outdir", output_dir, input_path]
#     subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
#     base = os.path.splitext(os.path.basename(input_path))[0]
#     return os.path.join(output_dir, f"{base}.pdf")

# def encode_pil_to_base64(pil_img):
#     buf = BytesIO()
#     pil_img.save(buf, format="JPEG", quality=85)
#     return base64.b64encode(buf.getvalue()).decode("utf-8")

# def encode_pixmap_to_base64(pix):
#     try:
#         img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
#     except:
#         img = Image.frombytes("RGBA", [pix.width, pix.height], pix.samples).convert("RGB")
#     return encode_pil_to_base64(img)

# def is_significant_image(pix, min_width=100, min_height=100):
#     return pix.width >= min_width and pix.height >= min_height



# # --- AI FUNCTIONS ---

# def analyze_image_with_gpt(base64_img):
#     try:
#         response = aoai_client.chat.completions.create(
#             model=AZURE_DEPLOYMENT,
#             messages=[
#                 {"role": "user", "content": [
#                     {"type": "text", "text": "Describe this image in detail for RAG context. Capture data points."},
#                     {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64_img}"}}
#                 ]}
#             ],
#             max_tokens=500
#         )
#         return response.choices[0].message.content
#     except Exception as e:
#         logging.warning(f"⚠️ Image analysis failed: {e}")
#         return ""

# def summarize_text(text, is_global=False):
#     try:
#         if is_global:
#             system_prompt = "You are an expert analyst. Create a comprehensive 3-5 sentence summary of the document based on the provided chunk summaries."
#             max_tok = 300
#         else:
#             system_prompt = "Summarize the following text segment in 1 concise sentence."
#             max_tok = 100

#         response = aoai_client.chat.completions.create(
#             model=AZURE_DEPLOYMENT,
#             messages=[
#                 {"role": "system", "content": system_prompt},
#                 {"role": "user", "content": text[:15000]} # Truncate to avoid context errors
#             ],
#             max_tokens=max_tok
#         )
#         return response.choices[0].message.content
#     except Exception as e:
#         logging.warning(f"⚠️ Summary failed: {e}")
#         return "Summary unavailable."



# # ======================================================
# # 4. FILE PROCESSING LOGIC
# # ======================================================

# def process_ppt(file_path, temp_dir):
#     # 1. Convert PPT -> PDF
#     pdf_path = convert_to_pdf_libreoffice(file_path, temp_dir)
#     file_uuid = str(uuid.uuid4())
#     filename = os.path.basename(file_path)

#     temp_chunks = []
#     chunk_summaries = []

#     doc = fitz.open(pdf_path)

#     # --- PASS 1: Content & Chunk Summaries ---
#     for i, page in enumerate(doc):
#         page_num = i + 1
#         pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
#         b64 = encode_pixmap_to_base64(pix)
        
#         desc = analyze_image_with_gpt(b64)
#         if not desc: desc = "Slide content unavailable."
        
#         c_summary = summarize_text(desc, is_global=False)
#         chunk_summaries.append(f"Slide {page_num}: {c_summary}")

#         temp_chunks.append({
#             "id": str(uuid.uuid4()),
#             "file_uuid": file_uuid,
#             "filename": filename,
#             "page_number": page_num,
#             "chunk_number": page_num,
#             "image": [b64],
#             "content": desc
#         })

#     doc.close()

#     # --- AGGREGATION: Global Summary ---
#     logging.info("📝 Synthesizing Global Summary from slides...")
#     concat_summary = "\n".join(chunk_summaries)
#     global_summary = summarize_text(concat_summary, is_global=True)

#     # --- PASS 2: Inject Global Summary ---
#     final_chunks = []
#     for chunk in temp_chunks:
#         chunk['chunk_summary'] = chunk_summaries[chunk['chunk_number'] - 1]
#         chunk['file_summary'] = global_summary
#         final_chunks.append(chunk)

#     if os.path.exists(pdf_path): os.remove(pdf_path)
#     return final_chunks


# def extract_pdf_offsets(pdf_path):
#     doc = fitz.open(pdf_path)
#     full_text = ""
#     page_map = []
#     curr_idx = 0

#     for page_num, page in enumerate(doc):
#         page_content = ""
#         blocks = page.get_text("dict")["blocks"]
#         blocks.sort(key=lambda b: (b["bbox"][1], b["bbox"][0]))

#         for block in blocks:
#             if block["type"] == 0: # Text
#                 for line in block["lines"]:
#                     for span in line["spans"]:
#                         page_content += span["text"] + " "
#                 page_content += "\n"
#             elif block["type"] == 1: # Image
#                 pix = fitz.Pixmap(block["image"])
#                 if is_significant_image(pix):
#                     b64 = encode_pixmap_to_base64(pix)
#                     desc = analyze_image_with_gpt(b64)
#                     if desc:
#                         img_id = str(uuid.uuid4())
#                         IMAGE_STORE[img_id] = b64
#                         page_content += f"\n[IMG_REF:{img_id}]\nDescription: {desc}\n"

#         start = curr_idx
#         end = start + len(page_content)
#         page_map.append({"page": page_num + 1, "start": start, "end": end})
#         full_text += page_content
#         curr_idx = end

#     doc.close()
#     return full_text, page_map


# def process_pdf_or_word(file_path, temp_dir, is_word=False):
#     pdf_path = file_path
#     if is_word:
#         pdf_path = convert_to_pdf_libreoffice(file_path, temp_dir)

#     full_text, page_map = extract_pdf_offsets(pdf_path)
#     text_chunks = text_splitter.split_text(full_text)

#     file_uuid = str(uuid.uuid4())
#     filename = os.path.basename(file_path)
#     cursor = 0

#     temp_chunks = []
#     chunk_summaries = []

#     logging.info(f"⏳ Processing {len(text_chunks)} chunks (Pass 1)...")

#     # --- PASS 1: Build Chunks ---
#     for i, txt in enumerate(text_chunks):
#         # Find rough page mapping
#         start_idx = full_text.find(txt, cursor)
#         if start_idx == -1: start_idx = cursor
#         end_idx = start_idx + len(txt)
#         cursor = start_idx + 1 # Move cursor forward

#         pages_covered = []
#         for m in page_map:
#             if start_idx < m["end"] and end_idx > m["start"]:
#                 pages_covered.append(m["page"])
#         primary_page = pages_covered[0] if pages_covered else 1

#         # Extract Images refs
#         imgs = []
#         matches = re.findall(r"\[IMG_REF:([a-f0-9\-]+)\]", txt)
#         for mid in matches:
#             if mid in IMAGE_STORE: imgs.append(IMAGE_STORE[mid])

#         c_summary = summarize_text(txt, is_global=False)
#         chunk_summaries.append(c_summary)

#         temp_chunks.append({
#             "id": str(uuid.uuid4()),
#             "file_uuid": file_uuid,
#             "filename": filename,
#             "page_number": primary_page,
#             "pages_covered": pages_covered,
#             "chunk_number": i + 1,
#             "image": imgs,
#             "content": txt,
#             "chunk_summary": c_summary
#         })

#     # --- AGGREGATION: Global Summary ---
#     logging.info("📝 Synthesizing Global Summary...")
#     concat_summary = " ".join(chunk_summaries)
#     global_summary = summarize_text(concat_summary, is_global=True)

#     # --- PASS 2: Inject Global Summary ---
#     final_results = []
#     for chunk in temp_chunks:
#         chunk['file_summary'] = global_summary
#         final_results.append(chunk)

#     IMAGE_STORE.clear()
#     if is_word and os.path.exists(pdf_path):
#         os.remove(pdf_path)
#     return final_results



# # ======================================================
# # 5. QDRANT STORAGE LOGIC
# # ======================================================

# def store_chunks_batch(chunks, client_name, stage_name):
#     """Encodes and upserts a list of chunks to Qdrant."""
#     if not chunks:
#         return

#     points = []
#     logging.info(f"🧠 Generating embeddings for {len(chunks)} chunks...")
    
#     # 1. Generate Embeddings (Batch encode is faster)
#     texts = [c['content'] for c in chunks]

#     response = aoai_client.embeddings.create(
#         model=EMBEDDING_MODEL_NAME,  # should be your Azure embedding deployment name
#         input=texts
#     )

#     embeddings = [e.embedding for e in response.data]


#     # 2. Construct Qdrant Points
#     for i, chunk in enumerate(chunks):
#         payload = {
#             "client": client_name,
#             "stage": stage_name,
#             "file_uuid": chunk['file_uuid'],
#             "filename": chunk['filename'],
#             "page_number": chunk['page_number'],
#             "content": chunk['content'],
#             "chunk_summary": chunk.get('chunk_summary', ''),
#             "file_summary": chunk.get('file_summary', ''),
#             # Warning: Storing base64 images in metadata is heavy. 
#             # Ideally store URL, but keeping per your logic:
#             "image": chunk.get('image', []) 
#         }

#         points.append(PointStruct(
#             id=chunk['id'],
#             vector=embeddings[i],
#             payload=payload
#         ))

#     # 3. Upsert in batches
#     BATCH_SIZE = 20

#     logging.info(f"⬆️ Uploading {len(points)} points to Qdrant in batches of {BATCH_SIZE}...")

#     for i in range(0, len(points), BATCH_SIZE):
#         batch = points[i:i + BATCH_SIZE]

#         qdrant_client.upsert(
#             collection_name=COLLECTION_NAME,
#             points=batch
#         )

#         logging.info(f"✅ Uploaded batch {(i // BATCH_SIZE) + 1}")




# # ======================================================
# # 6. MAIN EXECUTION LOOP
# # ======================================================

# def run_batch_process():
#     setup_qdrant()

#     blob_service = BlobServiceClient.from_connection_string(STORAGE_CONNECTION_STRING)
#     source_container = blob_service.get_container_client(SOURCE_CONTAINER)

#     temp_dir = "temp_batch_files"
#     if not os.path.exists(temp_dir): os.makedirs(temp_dir)

#     logging.info(f"🚀 Starting Batch Process...")

#     blobs = source_container.list_blobs(include=['metadata'])
    
#     for blob in blobs:
#         blob_name = blob.name
#         if blob_name.endswith("/"): continue

#         # --- SKIP LOGIC ---
#         metadata = blob.metadata if blob.metadata else {}
#         if metadata.get('processed') == 'yes':
#             logging.info(f"⏭️ Skipping: {blob_name} (Already processed)")
#             continue

#         logging.info(f"⬇️ Downloading: {blob_name}")
#         local_path = os.path.join(temp_dir, os.path.basename(blob_name))
#         source_blob_client = source_container.get_blob_client(blob_name)

#         try:
#             with open(local_path, "wb") as f:
#                 f.write(source_blob_client.download_blob().readall())

#             # --- PATH PARSING for Metadata ---
#             parts = blob_name.split('/')
#             if len(parts) >= 3:
#                 client_name, stage_name = parts[0], parts[1]
#             elif len(parts) == 2:
#                 client_name, stage_name = parts[0], "General"
#             else:
#                 client_name, stage_name = "UnknownClient", "General"

#             ext = os.path.splitext(blob_name)[1].lower()
#             chunks = []

#             # --- CHUNKING ---
#             if ext in [".ppt", ".pptx"]:
#                 chunks = process_ppt(local_path, temp_dir)
#             elif ext == ".pdf":
#                 chunks = process_pdf_or_word(local_path, temp_dir, is_word=False)
#             elif ext in [".doc", ".docx"]:
#                 chunks = process_pdf_or_word(local_path, temp_dir, is_word=True)
#             else:
#                 logging.warning(f"⚠️ Unsupported format: {ext}")
#                 os.remove(local_path)
#                 continue

#             # --- STORE TO QDRANT ---
#             store_chunks_batch(chunks, client_name, stage_name)

#             # --- MARK AS DONE ---
#             source_blob_client.set_blob_metadata(metadata={"processed": "yes"})
#             logging.info(f"✅ Finished: {blob_name}")

#         except Exception as e:
#             logging.error(f"❌ Error processing {blob_name}: {e}")
#             # Optional: Move to an 'error' folder or tag as error
#         finally:
#             if os.path.exists(local_path): os.remove(local_path)

#     logging.info("🏁 All done. Batch processing complete.")

# if __name__ == "__main__":
#     run_batch_process()


























# batchwise embedding and batchwise vector upload to vector db :




import os
import uuid
import base64
import subprocess
import logging
import shutil
import re
from io import BytesIO
from PIL import Image

# Azure & AI
from dotenv import load_dotenv
from openai import AzureOpenAI
from azure.storage.blob import BlobServiceClient
from langchain_text_splitters import RecursiveCharacterTextSplitter

# Vector DB & Embeddings
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct, Filter, FieldCondition, MatchValue
import fitz  # PyMuPDF



# ======================================================
# 1. CONFIGURATION
# ======================================================
load_dotenv()
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# Azure OpenAI Config
AZURE_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
AZURE_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
AZURE_DEPLOYMENT = os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o-mini")

# Azure Storage Config
STORAGE_CONNECTION_STRING = os.getenv("AzureWebJobsStorage")
SOURCE_CONTAINER = os.getenv("Source_container")

# Qdrant Config
QDRANT_URL = os.getenv("QDRANT_URL")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
COLLECTION_NAME = os.getenv("Collection_name")
EMBEDDING_MODEL_NAME = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT")  # 384 dimensions



# ======================================================
# 2. INITIALIZE CLIENTS
# ======================================================

# Check critical env vars
if not AZURE_API_KEY or not STORAGE_CONNECTION_STRING:
    logging.error("❌ Missing Azure configuration in .env")
    exit(1)

# Azure OpenAI Client
aoai_client = AzureOpenAI(
    api_key=AZURE_API_KEY,
    azure_endpoint=AZURE_ENDPOINT,
    api_version="2024-02-15-preview"
)

# Text Splitter
text_splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
    model_name="text-embedding-ada-002", # Used only for token counting logic
    chunk_size=1000,
    chunk_overlap=150
)



# Qdrant Client
qdrant_client = QdrantClient(
    url=QDRANT_URL,
    api_key=QDRANT_API_KEY,
    timeout=60
)


# Global Image Store for PDF processing
IMAGE_STORE = {}



# ======================================================
# 3. HELPER FUNCTIONS
# ======================================================

def setup_qdrant():
    """Ensures Qdrant collection exists."""
    try:
        if not qdrant_client.collection_exists(collection_name=COLLECTION_NAME):
            logging.info(f"🆕 Creating Qdrant collection: {COLLECTION_NAME}")
            qdrant_client.create_collection(
                collection_name=COLLECTION_NAME,
                vectors_config=VectorParams(size=1536, distance=Distance.COSINE)
            )
        else:
            logging.info(f"✅ Qdrant collection {COLLECTION_NAME} exists.")
    except Exception as e:
        logging.error(f"❌ Failed to connect/create Qdrant collection: {e}")




def find_soffice():
    """Finds LibreOffice executable, preferring .exe over .com on Windows."""
    # check specific windows paths first
    if os.name == 'nt':
        candidates = [
            r"C:\Program Files\LibreOffice\program\soffice.exe",
            r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        ]
        for c in candidates:
            if os.path.exists(c): return c
            
    # Fallback to path
    path = shutil.which("soffice")
    if path: return path
    
    raise FileNotFoundError("LibreOffice not found. Please install it/add to PATH.")




def convert_to_pdf_libreoffice(input_path, output_dir):
    soffice = find_soffice()

    # 1. Use ABSOLUTE paths (Critical for LibreOffice on Windows)
    abs_input_path = os.path.abspath(input_path)
    abs_output_dir = os.path.abspath(output_dir)

    if not os.path.exists(abs_input_path):
        raise FileNotFoundError(f"Input file not found: {abs_input_path}")

    import tempfile
    # Create a temp directory for the profile
    lo_profile = tempfile.mkdtemp()
    
    # 2. Format UserInstallation URL correctly for Windows
    # Windows needs: file:///C:/path/to/profile
    profile_uri = lo_profile.replace('\\', '/')
    if not profile_uri.startswith('/'):
        profile_uri = '/' + profile_uri
    user_installation_arg = f"-env:UserInstallation=file://{profile_uri}"

    try:
        cmd = [
            soffice,
            user_installation_arg,
            "--headless",
            "--nologo",
            "--nolockcheck",
            "--nodefault",
            "--nofirststartwizard",
            "--convert-to", "pdf",
            "--outdir", abs_output_dir, # Use absolute path
            abs_input_path              # Use absolute path
        ]

        logging.info(f"🔄 Converting: {os.path.basename(input_path)}")
        
        # Run conversion
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=300 # Increased timeout for heavy PPTX
        )

        if result.returncode != 0:
            # Decode error for debugging
            err_msg = result.stderr.decode('utf-8', errors='ignore')
            raise Exception(f"LibreOffice failed with code {result.returncode}. Error: {err_msg}")

        # Check if PDF was actually created
        base = os.path.splitext(os.path.basename(input_path))[0]
        pdf_path = os.path.join(abs_output_dir, f"{base}.pdf")
        
        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"Conversion failed, PDF not found at: {pdf_path}")
            
        return pdf_path

    finally:
        # Cleanup temp profile
        try:
            shutil.rmtree(lo_profile, ignore_errors=True)
        except:
            pass

        

def encode_pil_to_base64(pil_img):
    buf = BytesIO()
    pil_img.save(buf, format="JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode("utf-8")

def encode_pixmap_to_base64(pix):
    try:
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    except:
        img = Image.frombytes("RGBA", [pix.width, pix.height], pix.samples).convert("RGB")
    return encode_pil_to_base64(img)

def is_significant_image(pix, min_width=100, min_height=100):
    return pix.width >= min_width and pix.height >= min_height



# --- AI FUNCTIONS ---

def analyze_image_with_gpt(base64_img):
    try:
        response = aoai_client.chat.completions.create(
            model=AZURE_DEPLOYMENT,
            messages=[
                {"role": "user", "content": [
                    {"type": "text", "text": "Describe this image in detail for RAG context. Capture data points."},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64_img}"}}
                ]}
            ],
            max_tokens=500
        )
        return response.choices[0].message.content
    except Exception as e:
        logging.warning(f"⚠️ Image analysis failed: {e}")
        return ""

def summarize_text(text, is_global=False):
    try:
        if is_global:
            system_prompt = "You are an expert analyst. Create a comprehensive 3-5 sentence summary of the document based on the provided chunk summaries."
            max_tok = 300
        else:
            system_prompt = "Summarize the following text segment in 1 concise sentence."
            max_tok = 100

        response = aoai_client.chat.completions.create(
            model=AZURE_DEPLOYMENT,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": text[:15000]} # Truncate to avoid context errors
            ],
            max_tokens=max_tok
        )
        return response.choices[0].message.content
    except Exception as e:
        logging.warning(f"⚠️ Summary failed: {e}")
        return "Summary unavailable."



# ======================================================
# 4. FILE PROCESSING LOGIC
# ======================================================

def process_ppt(file_path, temp_dir):
    # 1. Convert PPT -> PDF
    pdf_path = convert_to_pdf_libreoffice(file_path, temp_dir)
    file_uuid = str(uuid.uuid4())
    filename = os.path.basename(file_path)

    temp_chunks = []
    chunk_summaries = []

    doc = fitz.open(pdf_path)

    # --- PASS 1: Content & Chunk Summaries ---
    for i, page in enumerate(doc):
        page_num = i + 1
        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
        b64 = encode_pixmap_to_base64(pix)
        
        desc = analyze_image_with_gpt(b64)
        if not desc: desc = "Slide content unavailable."
        
        c_summary = summarize_text(desc, is_global=False)
        chunk_summaries.append(f"Slide {page_num}: {c_summary}")

        temp_chunks.append({
            "id": str(uuid.uuid4()),
            "file_uuid": file_uuid,
            "filename": filename,
            "page_number": page_num,
            "chunk_number": page_num,
            "image": [b64],
            "content": desc
        })

    doc.close()

    # --- AGGREGATION: Global Summary ---
    logging.info("📝 Synthesizing Global Summary from slides...")
    concat_summary = "\n".join(chunk_summaries)
    global_summary = summarize_text(concat_summary, is_global=True)

    # --- PASS 2: Inject Global Summary ---
    final_chunks = []
    for chunk in temp_chunks:
        chunk['chunk_summary'] = chunk_summaries[chunk['chunk_number'] - 1]
        chunk['file_summary'] = global_summary
        final_chunks.append(chunk)

    if os.path.exists(pdf_path): os.remove(pdf_path)
    return final_chunks


def extract_pdf_offsets(pdf_path):
    doc = fitz.open(pdf_path)
    full_text = ""
    page_map = []
    curr_idx = 0

    for page_num, page in enumerate(doc):
        page_content = ""
        blocks = page.get_text("dict")["blocks"]
        blocks.sort(key=lambda b: (b["bbox"][1], b["bbox"][0]))

        for block in blocks:
            if block["type"] == 0: # Text
                for line in block["lines"]:
                    for span in line["spans"]:
                        page_content += span["text"] + " "
                page_content += "\n"
            elif block["type"] == 1: # Image
                pix = fitz.Pixmap(block["image"])
                if is_significant_image(pix):
                    b64 = encode_pixmap_to_base64(pix)
                    desc = analyze_image_with_gpt(b64)
                    if desc:
                        img_id = str(uuid.uuid4())
                        IMAGE_STORE[img_id] = b64
                        page_content += f"\n[IMG_REF:{img_id}]\nDescription: {desc}\n"

        start = curr_idx
        end = start + len(page_content)
        page_map.append({"page": page_num + 1, "start": start, "end": end})
        full_text += page_content
        curr_idx = end

    doc.close()
    return full_text, page_map


def process_pdf_or_word(file_path, temp_dir, is_word=False):
    pdf_path = file_path
    if is_word:
        pdf_path = convert_to_pdf_libreoffice(file_path, temp_dir)

    full_text, page_map = extract_pdf_offsets(pdf_path)
    text_chunks = text_splitter.split_text(full_text)

    file_uuid = str(uuid.uuid4())
    filename = os.path.basename(file_path)
    cursor = 0

    temp_chunks = []
    chunk_summaries = []

    logging.info(f"⏳ Processing {len(text_chunks)} chunks (Pass 1)...")

    # --- PASS 1: Build Chunks ---
    for i, txt in enumerate(text_chunks):
        # Find rough page mapping
        start_idx = full_text.find(txt, cursor)
        if start_idx == -1: start_idx = cursor
        end_idx = start_idx + len(txt)
        cursor = start_idx + 1 # Move cursor forward

        pages_covered = []
        for m in page_map:
            if start_idx < m["end"] and end_idx > m["start"]:
                pages_covered.append(m["page"])
        primary_page = pages_covered[0] if pages_covered else 1

        # Extract Images refs
        imgs = []
        matches = re.findall(r"\[IMG_REF:([a-f0-9\-]+)\]", txt)
        for mid in matches:
            if mid in IMAGE_STORE: imgs.append(IMAGE_STORE[mid])

        c_summary = summarize_text(txt, is_global=False)
        chunk_summaries.append(c_summary)

        temp_chunks.append({
            "id": str(uuid.uuid4()),
            "file_uuid": file_uuid,
            "filename": filename,
            "page_number": primary_page,
            "pages_covered": pages_covered,
            "chunk_number": i + 1,
            "image": imgs,
            "content": txt,
            "chunk_summary": c_summary
        })

    # --- AGGREGATION: Global Summary ---
    logging.info("📝 Synthesizing Global Summary...")
    concat_summary = " ".join(chunk_summaries)
    global_summary = summarize_text(concat_summary, is_global=True)

    # --- PASS 2: Inject Global Summary ---
    final_results = []
    for chunk in temp_chunks:
        chunk['file_summary'] = global_summary
        final_results.append(chunk)

    IMAGE_STORE.clear()
    if is_word and os.path.exists(pdf_path):
        os.remove(pdf_path)
    return final_results



# ======================================================
# 5. QDRANT STORAGE LOGIC
# ======================================================

def store_chunks_batch(chunks, client_name, stage_name):
    """Encodes and upserts a list of chunks to Qdrant."""
    if not chunks:
        return

    points = []
    logging.info(f"🧠 Generating embeddings for {len(chunks)} chunks...")
    
    # 1. Generate Embeddings (Batch encode is faster)
    texts = [c['content'] for c in chunks]

    EMBED_BATCH_SIZE = 50  # Safe size for Azure embedding calls
    embeddings = []

    for i in range(0, len(texts), EMBED_BATCH_SIZE):
        batch_texts = texts[i:i + EMBED_BATCH_SIZE]

        response = aoai_client.embeddings.create(
            model=EMBEDDING_MODEL_NAME,
            input=batch_texts
        )

        batch_embeddings = [e.embedding for e in response.data]
        embeddings.extend(batch_embeddings)

        logging.info(f"✅ Generated embedding batch {(i // EMBED_BATCH_SIZE) + 1}")


    # 2. Construct Qdrant Points
    for i, chunk in enumerate(chunks):
        payload = {
            "client": client_name,
            "stage": stage_name,
            "file_uuid": chunk['file_uuid'],
            "filename": chunk['filename'],
            "page_number": chunk['page_number'],
            "content": chunk['content'],
            "chunk_summary": chunk.get('chunk_summary', ''),
            "file_summary": chunk.get('file_summary', ''),
            # Warning: Storing base64 images in metadata is heavy. 
            # Ideally store URL, but keeping per your logic:
            "image": chunk.get('image', []) 
        }

        points.append(PointStruct(
            id=chunk['id'],
            vector=embeddings[i],
            payload=payload
        ))

    # 3. Upsert in batches
    BATCH_SIZE = 20

    logging.info(f"⬆️ Uploading {len(points)} points to Qdrant in batches of {BATCH_SIZE}...")

    for i in range(0, len(points), BATCH_SIZE):
        batch = points[i:i + BATCH_SIZE]

        qdrant_client.upsert(
            collection_name=COLLECTION_NAME,
            points=batch
        )

        logging.info(f"✅ Uploaded batch {(i // BATCH_SIZE) + 1}")




# ======================================================
# 6. MAIN EXECUTION LOOP
# ======================================================

def run_batch_process():
    setup_qdrant()

    blob_service = BlobServiceClient.from_connection_string(STORAGE_CONNECTION_STRING)
    source_container = blob_service.get_container_client(SOURCE_CONTAINER)

    temp_dir = "temp_batch_files"
    if not os.path.exists(temp_dir): os.makedirs(temp_dir)

    logging.info(f"🚀 Starting Batch Process...")

    blobs = source_container.list_blobs(include=['metadata'])
    
    for blob in blobs:
        blob_name = blob.name

        # 1. Skip folder placeholders (CRITICAL FIX)
        if blob.size == 0:
            logging.info(f"⏭️ Skipping folder: {blob_name}")
            continue

        # 2. Extra safety for ADLS
        if blob.metadata and blob.metadata.get("hdi_isfolder"):
            logging.info(f"⏭️ Skipping ADLS folder: {blob_name}")
            continue

        # 3. Skip if ends with slash (old logic)
        if blob_name.endswith("/"): 
            continue

        # --- SKIP LOGIC ---
        metadata = blob.metadata if blob.metadata else {}
        if metadata.get('processed') == 'yes':
            logging.info(f"⏭️ Skipping: {blob_name} (Already processed)")
            continue

        logging.info(f"⬇️ Downloading: {blob_name}")
        local_path = os.path.join(temp_dir, os.path.basename(blob_name))
        source_blob_client = source_container.get_blob_client(blob_name)

        try:
            with open(local_path, "wb") as f:
                f.write(source_blob_client.download_blob().readall())

            # --- PATH PARSING for Metadata ---
            parts = blob_name.split('/')
            if len(parts) >= 3:
                client_name, stage_name = parts[0], parts[1]
            elif len(parts) == 2:
                client_name, stage_name = parts[0], "General"
            else:
                client_name, stage_name = "UnknownClient", "General"

            ext = os.path.splitext(blob_name)[1].lower()
            chunks = []

            # --- CHUNKING ---
            if ext in [".ppt", ".pptx"]:
                chunks = process_ppt(local_path, temp_dir)
            elif ext == ".pdf":
                chunks = process_pdf_or_word(local_path, temp_dir, is_word=False)
            elif ext in [".doc", ".docx"]:
                chunks = process_pdf_or_word(local_path, temp_dir, is_word=True)
            else:
                logging.warning(f"⚠️ Unsupported format: {ext}")
                os.remove(local_path)
                continue

            # --- STORE TO QDRANT ---
            store_chunks_batch(chunks, client_name, stage_name)

            # --- MARK AS DONE ---
            source_blob_client.set_blob_metadata(metadata={"processed": "yes"})
            logging.info(f"✅ Finished: {blob_name}")

        except Exception as e:
            logging.error(f"❌ Error processing {blob_name}: {e}")
            # Optional: Move to an 'error' folder or tag as error
        finally:
            if os.path.exists(local_path): os.remove(local_path)

    logging.info("🏁 All done. Batch processing complete.")

if __name__ == "__main__":
    run_batch_process()