


# # uppdated with query augmentation and document name :

# import os
# import logging
# from dotenv import load_dotenv
# from openai import AzureOpenAI
# from qdrant_client import QdrantClient
# from qdrant_client.models import (
#     Filter,
#     FieldCondition,
#     MatchValue,
#     VectorParams,
#     Distance
# )

# # =====================================================
# # CONFIGURATION
# # =====================================================

# load_dotenv()
# logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')

# # Azure Config
# AZURE_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
# AZURE_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
# # Ensure this matches your Azure model deployment name (e.g., "text-embedding-ada-002")
# EMBEDDING_MODEL_NAME = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT") 

# # Qdrant Config
# QDRANT_URL = os.getenv("QDRANT_URL")
# QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
# COLLECTION_NAME = os.getenv("Collection_name")




# # =====================================================
# # INITIALIZE CLIENTS
# # =====================================================

# # 1. Initialize Azure OpenAI Client
# aoai_client = AzureOpenAI(
#     api_key=AZURE_API_KEY,
#     azure_endpoint=AZURE_ENDPOINT,
#     api_version="2024-02-15-preview"
# )

# # 2. Initialize Qdrant Client
# qdrant_client = QdrantClient(
#     url=QDRANT_URL,
#     api_key=QDRANT_API_KEY
# )



# # =====================================================
# # SETUP
# # =====================================================

# def setup_qdrant():
#     """Ensure collection exists."""
#     if not qdrant_client.collection_exists(collection_name=COLLECTION_NAME):
#         qdrant_client.create_collection(
#             collection_name=COLLECTION_NAME,
#             vectors_config=VectorParams(
#                 size=1536,  # 1536 for text-embedding-ada-002
#                 distance=Distance.COSINE
#             )
#         )



# def ensure_payload_indexes():
#     """Create payload indexes for metadata filtering (Speed Optimization)."""
#     # Index for 'client'
#     qdrant_client.create_payload_index(
#         collection_name=COLLECTION_NAME,
#         field_name="client",
#         field_schema="keyword" # 'keyword' is best for exact string matches
#     )
    
#     # Index for 'stage'
#     qdrant_client.create_payload_index(
#         collection_name=COLLECTION_NAME,
#         field_name="stage",
#         field_schema="keyword"
#     )

#     # Index for 'filename'
#     qdrant_client.create_payload_index(
#         collection_name=COLLECTION_NAME,
#         field_name="filename",
#         field_schema="keyword"
#     )
#     logging.info("✅ Payload indexes ensured for 'client' and 'stage'.")



# # =====================================================
# # HELPER: GENERATE EMBEDDING
# # =====================================================

# def get_embedding(text):
#     """Generates embedding using Azure OpenAI."""
#     try:
#         response = aoai_client.embeddings.create(
#             model=EMBEDDING_MODEL_NAME,
#             input=text
#         )
#         return response.data[0].embedding
#     except Exception as e:
#         logging.error(f"❌ Azure Embedding Error: {e}")
#         return None




# # =====================================================
# # HELPER: QUERY REWRITING (Stage-Aware Strengthening)
# # =====================================================

# def rewrite_query(original_query: str, client_name: str, stage_name: str, document_name: str = None):

#     """
#     Rewrites user query to improve semantic retrieval accuracy.
#     Keeps intent same but strengthens context using client and stage.
#     """

#     try:
#         prompt = f"""
# You are an document retrieval assistant.

# You are an search query optimization specialist.

# Guidelines:
# - Preserve the exact meaning.
# - Do NOT introduce assumptions.
# - Make the query more specific and document-focused.
# - Include relevant semantic variations of important terms.
# - Emphasize details that would help distinguish between similar documents in the same stage.
# - Keep it concise and optimized for vector search.

# Client: {client_name}
# Stage: {stage_name}
# Document: {document_name if document_name else "All documents in this stage"}

# User Query:
# {original_query}

# Rewritten Query:
# """

#         response = aoai_client.chat.completions.create(
#             model="gpt-4o",   # use your deployed chat model name
#             messages=[{"role": "user", "content": prompt}],
#             temperature=0.2
#         )

#         rewritten = response.choices[0].message.content.strip()

#         logging.info(f"🔁 Rewritten Query: {rewritten}")

#         return rewritten

#     except Exception as e:
#         logging.error(f"❌ Query Rewriting Error: {e}")
#         return original_query  # fallback to original

    


# # =====================================================
# # RETRIEVAL FUNCTION
# # =====================================================

# def retrieve_top_chunks(
#     query: str,
#     client_name: str,
#     stage_name: str,
#     document_name: str = None,
#     top_k: int = 4
# ):
#     logging.info(f"🔍 Searching for client='{client_name}', stage='{stage_name}'")

#     # STEP 1: Rewrite Query (Augmentation)
#     optimized_query = rewrite_query(query, client_name, stage_name, document_name)



#     # 👇 ADD DEBUG PRINTS HERE
#     print("\nOriginal Query:", query)
#     print("Rewritten Query:", optimized_query)
#     print("-" * 60)


#     # STEP 2: Generate Embedding from rewritten query
#     query_embedding = get_embedding(optimized_query)
#     if not query_embedding:
#         return []



#     # STEP 3: Metadata Filter
#     must_conditions = [
#         FieldCondition(key="client", match=MatchValue(value=client_name)),
#         FieldCondition(key="stage", match=MatchValue(value=stage_name))
#     ]

#     if document_name:
#         must_conditions.append(
#             FieldCondition(key="filename", match=MatchValue(value=document_name))
#         )

#     filter_obj = Filter(must=must_conditions)




#     # STEP 4: ANN Vector Search (Using query_points instead of search)
#     try:
#         search_results = qdrant_client.query_points(
#             collection_name=COLLECTION_NAME,
#             query=query_embedding,  # Pass the vector here
#             query_filter=filter_obj,
#             limit=top_k,
#             with_payload=True
#         )
        
#         # query_points returns an object with a .points attribute
#         return search_results.points

#     except AttributeError:
#         # Fallback for very old versions (just in case)
#         return qdrant_client.search(
#             collection_name=COLLECTION_NAME,
#             query_vector=query_embedding,
#             query_filter=filter_obj,
#             limit=top_k,
#             with_payload=True
#         )



# # =====================================================
# # CLI INTERFACE
# # =====================================================

# def chat():
#     print("\n Retrieval (ANN + Metadata Filter)\n")

#     client_name = input("🏢 Enter client name: ").strip()
#     if not client_name: return

#     stage_name = input("📌 Enter stage name: ").strip()
#     if not stage_name: return

#     document_name = input("📄 Enter document name (optional, press Enter to skip): ").strip()
#     if document_name == "":
#         document_name = None

#     query = input("❓ Enter your question: ").strip()
#     if not query: return

#     try:
#         results = retrieve_top_chunks(
#             query=query,
#             client_name=client_name,
#             stage_name=stage_name,
#             document_name=document_name,
#             top_k=4
#     )

#         print("\n📌 Top 4 Retrieved Chunks:\n")

#         if not results:
#             print("❌ No matching chunks found.")
#             return

#         for i, hit in enumerate(results):
#             payload = hit.payload
#             print(f"\n{'='*60}")
#             print(f"Chunk {i+1}")
#             print(f"Score: {hit.score:.4f}")
#             print(f"File: {payload.get('filename', 'N/A')}")
#             print(f"Page: {payload.get('page_number', 'N/A')}")
#             print(f"Summary: {payload.get('chunk_summary', 'N/A')}")
#             print(f"Content Preview:\n{payload.get('content', '')[:500]}...")
#             print(f"{'='*60}")
            
#     except Exception as e:
#         print(f"❌ Error during retrieval: {e}")
#         logging.error(e)



# # =====================================================
# # MAIN
# # =====================================================

# if __name__ == "__main__":
#     setup_qdrant()
#     ensure_payload_indexes()
#     chat()



































# # uppdated with multiquery retrieval function + Manual ingestion of client,stage,files:

# import os
# import logging
# from dotenv import load_dotenv
# from openai import AzureOpenAI
# from qdrant_client import QdrantClient
# from qdrant_client.models import (
#     Filter,
#     FieldCondition,
#     MatchValue,
#     VectorParams,
#     Distance
# )

# # =====================================================
# # CONFIGURATION
# # =====================================================

# load_dotenv()
# logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')

# # Azure Config
# AZURE_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
# AZURE_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
# # Ensure this matches your Azure model deployment name (e.g., "text-embedding-ada-002")
# EMBEDDING_MODEL_NAME = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT") 

# # Qdrant Config
# QDRANT_URL = os.getenv("QDRANT_URL")
# QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
# COLLECTION_NAME = os.getenv("Collection_name")




# # =====================================================
# # INITIALIZE CLIENTS
# # =====================================================

# # 1. Initialize Azure OpenAI Client
# aoai_client = AzureOpenAI(
#     api_key=AZURE_API_KEY,
#     azure_endpoint=AZURE_ENDPOINT,
#     api_version="2024-02-15-preview"
# )

# # 2. Initialize Qdrant Client
# qdrant_client = QdrantClient(
#     url=QDRANT_URL,
#     api_key=QDRANT_API_KEY
# )



# # =====================================================
# # SETUP
# # =====================================================

# def setup_qdrant():
#     """Ensure collection exists."""
#     if not qdrant_client.collection_exists(collection_name=COLLECTION_NAME):
#         qdrant_client.create_collection(
#             collection_name=COLLECTION_NAME,
#             vectors_config=VectorParams(
#                 size=1536,  # 1536 for text-embedding-ada-002
#                 distance=Distance.COSINE
#             )
#         )



# def ensure_payload_indexes():
#     """Create payload indexes for metadata filtering (Speed Optimization)."""
#     # Index for 'client'
#     qdrant_client.create_payload_index(
#         collection_name=COLLECTION_NAME,
#         field_name="client",
#         field_schema="keyword" # 'keyword' is best for exact string matches
#     )
    
#     # Index for 'stage'
#     qdrant_client.create_payload_index(
#         collection_name=COLLECTION_NAME,
#         field_name="stage",
#         field_schema="keyword"
#     )

#     # Index for 'filename'
#     qdrant_client.create_payload_index(
#         collection_name=COLLECTION_NAME,
#         field_name="filename",
#         field_schema="keyword"
#     )
#     logging.info("✅ Payload indexes ensured for 'client','stage', and 'filename'.")



# # =====================================================
# # HELPER: GENERATE EMBEDDING
# # =====================================================

# def get_embedding(text):
#     """Generates embedding using Azure OpenAI."""
#     try:
#         response = aoai_client.embeddings.create(
#             model=EMBEDDING_MODEL_NAME,
#             input=text
#         )
#         return response.data[0].embedding
#     except Exception as e:
#         logging.error(f"❌ Azure Embedding Error: {e}")
#         return None




# # =====================================================
# # HELPER: QUERY REWRITING (Stage-Aware Strengthening)
# # =====================================================

# def rewrite_query(original_query: str, client_name: str, stage_name: str, document_name: str = None):

#     """
#     Rewrites user query to improve semantic retrieval accuracy.
#     Keeps intent same but strengthens context using client and stage.
#     """

#     try:
#         prompt = f"""
# You are a document retrieval optimization assistant.

# Guidelines:
# - Preserve the exact meaning.
# - Do NOT introduce assumptions.
# - Make the query more specific and document-focused.
# - Emphasize different aspects of the question
# - Include relevant semantic variations of important terms.
# - Emphasize details that would help distinguish between similar documents in the same stage.
# - Keep it concise and optimized for vector search.

# Client: {client_name}
# Stage: {stage_name}
# Document: {document_name if document_name else "All documents in this stage"}

# User Query:
# {original_query}

# Rewritten Query:
# """

#         response = aoai_client.chat.completions.create(
#             model="gpt-4o",   # use your deployed chat model name
#             messages=[{"role": "user", "content": prompt}],
#             temperature=0.2
#         )

#         rewritten = response.choices[0].message.content.strip()

#         logging.info(f"🔁 Rewritten Query: {rewritten}")

#         return rewritten

#     except Exception as e:
#         logging.error(f"❌ Query Rewriting Error: {e}")
#         return original_query  # fallback to original



# # =====================================================
# # Multi-Rewrite Function
# # =====================================================

# def generate_multiple_rewrites(original_query, client_name, stage_name, document_name=None):
#     """
#     Generates 3 semantically varied rewritten queries.
#     """

#     rewrites = []

#     # First rewrite (your existing strengthening logic)
#     rewrite1 = rewrite_query(original_query, client_name, stage_name, document_name)
#     rewrites.append(rewrite1)

#     # Second rewrite – focus on synonyms & terminology
#     rewrite2_prompt = f"""
# Rewrite the following question using alternative terminology and synonyms.
# Preserve exact meaning.

# Client: {client_name}
# Stage: {stage_name}
# Document: {document_name if document_name else "All documents"}

# Question:
# {original_query}
# """

#     response2 = aoai_client.chat.completions.create(
#         model="gpt-4o",
#         messages=[{"role": "user", "content": rewrite2_prompt}],
#         temperature=0.3
#     )

#     rewrite2 = response2.choices[0].message.content.strip()
#     rewrites.append(rewrite2)

#     # Third rewrite – expand conceptually
#     rewrite3_prompt = f"""
# Rewrite the question by expanding key concepts
# so it becomes more retrieval-friendly but keeps meaning identical.

# Question:
# {original_query}
# """

#     response3 = aoai_client.chat.completions.create(
#         model="gpt-4o",
#         messages=[{"role": "user", "content": rewrite3_prompt}],
#         temperature=0.3
#     )

#     rewrite3 = response3.choices[0].message.content.strip()
#     rewrites.append(rewrite3)

#         # Remove duplicates and empty rewrites
#     cleaned = []
#     seen = set()

#     for r in rewrites:
#         if r and r.strip().lower() not in seen and r.strip().lower() != original_query.strip().lower():
#             cleaned.append(r.strip())
#             seen.add(r.strip().lower())

#     return cleaned
    


# # =====================================================
# # RETRIEVAL FUNCTION
# # =====================================================
# def retrieve_top_chunks(
#     query: str,
#     client_name: str,
#     stage_name: str,
#     document_name: str = None,
#     top_k: int = 4
# ):
#     logging.info(f"🔍 Searching for client='{client_name}', stage='{stage_name}'")

#     # STEP 1: Generate multiple queries
#     rewritten_queries = generate_multiple_rewrites(
#         query, client_name, stage_name, document_name
#     )

#     all_queries = [query] + rewritten_queries

#     print("\nOriginal Query:", query)
#     print("Generated Queries:")
#     for i, q in enumerate(all_queries):
#         print(f"{i+1}. {q}")
#     print("-" * 60)

#     # STEP 2: Metadata Filter
#     must_conditions = [
#         FieldCondition(key="client", match=MatchValue(value=client_name)),
#         FieldCondition(key="stage", match=MatchValue(value=stage_name))
#     ]

#     if document_name:
#         must_conditions.append(
#             FieldCondition(key="filename", match=MatchValue(value=document_name))
#         )

#     filter_obj = Filter(must=must_conditions)

#     pooled_chunks = []

#     # STEP 3: Retrieve top 5 for each query
#     for q in all_queries:
#         embedding = get_embedding(q)
#         if not embedding:
#             continue

#         results = qdrant_client.query_points(
#             collection_name=COLLECTION_NAME,
#             query=embedding,
#             query_filter=filter_obj,
#             limit=5,
#             with_payload=True,
#             with_vectors=False   # 🔥 REQUIRED
#         )

#         pooled_chunks.extend(results.points)

#     if not pooled_chunks:
#         return []

#     # STEP 4: Remove duplicates (keep highest score version)
#     unique_chunks = {}

#     for chunk in pooled_chunks:
#         if chunk.id not in unique_chunks:
#             unique_chunks[chunk.id] = chunk
#         else:
#             # Keep the chunk with higher score
#             if chunk.score > unique_chunks[chunk.id].score:
#                 unique_chunks[chunk.id] = chunk

#     pooled_unique = list(unique_chunks.values())

#     # STEP 5: Final ranking using Qdrant cosine scores
#     # Qdrant already returns cosine similarity score,
#     # so we simply sort pooled results by score

#     reranked = sorted(
#         pooled_unique,
#         key=lambda x: x.score,
#         reverse=True
#     )

#     return reranked[:top_k]



# # =====================================================
# # CLI INTERFACE
# # =====================================================

# def chat():
#     print("\n Retrieval (ANN + Metadata Filter)\n")

#     client_name = input("🏢 Enter client name: ").strip()
#     if not client_name: return

#     stage_name = input("📌 Enter stage name: ").strip()
#     if not stage_name: return

#     document_name = input("📄 Enter document name (optional, press Enter to skip): ").strip()
#     if document_name == "":
#         document_name = None

#     query = input("❓ Enter your question: ").strip()
#     if not query: return

#     try:
#         results = retrieve_top_chunks(
#             query=query,
#             client_name=client_name,
#             stage_name=stage_name,
#             document_name=document_name,
#             top_k=4
#     )

#         print("\n📌 Top 4 Retrieved Chunks:\n")

#         if not results:
#             print("❌ No matching chunks found.")
#             return
        
#         # Calculate average confidence
#         if results:
#             avg_score = sum(hit.score for hit in results) / len(results)
#             print(f"\n🔎 Retrieval Confidence Score: {avg_score:.4f}")

#         for i, hit in enumerate(results):
#             payload = hit.payload
#             print(f"\n{'='*60}")
#             print(f"Chunk {i+1}")
#             print(f"Score: {hit.score:.4f}")
#             print(f"File: {payload.get('filename', 'N/A')}")
#             print(f"Page: {payload.get('page_number', 'N/A')}")
#             print(f"Summary: {payload.get('chunk_summary', 'N/A')}")
#             print(f"Content Preview:\n{payload.get('content', '')[:500]}...")
#             print(f"{'='*60}")
            
#     except Exception as e:
#         print(f"❌ Error during retrieval: {e}")
#         logging.error(e)



# # =====================================================
# # MAIN
# # =====================================================

# if __name__ == "__main__":
#     setup_qdrant()
#     ensure_payload_indexes()
#     chat()






















# # uppdated with multiquery retrieval function:

# import os
# import logging
# from dotenv import load_dotenv
# from openai import AzureOpenAI
# from qdrant_client import QdrantClient
# from qdrant_client.models import (
#     Filter,
#     FieldCondition,
#     MatchValue,
#     VectorParams,
#     Distance
# )

# # =====================================================
# # CONFIGURATION
# # =====================================================

# load_dotenv()
# logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')

# # Azure Config
# AZURE_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
# AZURE_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
# # Ensure this matches your Azure model deployment name (e.g., "text-embedding-ada-002")
# EMBEDDING_MODEL_NAME = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT") 

# # Qdrant Config
# QDRANT_URL = os.getenv("QDRANT_URL")
# QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
# COLLECTION_NAME = os.getenv("Collection_name")




# # =====================================================
# # INITIALIZE CLIENTS
# # =====================================================

# # 1. Initialize Azure OpenAI Client
# aoai_client = AzureOpenAI(
#     api_key=AZURE_API_KEY,
#     azure_endpoint=AZURE_ENDPOINT,
#     api_version="2024-02-15-preview"
# )

# # 2. Initialize Qdrant Client
# qdrant_client = QdrantClient(
#     url=QDRANT_URL,
#     api_key=QDRANT_API_KEY
# )



# # =====================================================
# # SETUP
# # =====================================================

# def setup_qdrant():
#     """Ensure collection exists."""
#     if not qdrant_client.collection_exists(collection_name=COLLECTION_NAME):
#         qdrant_client.create_collection(
#             collection_name=COLLECTION_NAME,
#             vectors_config=VectorParams(
#                 size=1536,  # 1536 for text-embedding-ada-002
#                 distance=Distance.COSINE
#             )
#         )



# def ensure_payload_indexes():
#     """Create payload indexes for metadata filtering (Speed Optimization)."""
#     # Index for 'client'
#     qdrant_client.create_payload_index(
#         collection_name=COLLECTION_NAME,
#         field_name="client",
#         field_schema="keyword" # 'keyword' is best for exact string matches
#     )
    
#     # Index for 'stage'
#     qdrant_client.create_payload_index(
#         collection_name=COLLECTION_NAME,
#         field_name="stage",
#         field_schema="keyword"
#     )

#     # Index for 'filename'
#     qdrant_client.create_payload_index(
#         collection_name=COLLECTION_NAME,
#         field_name="filename",
#         field_schema="keyword"
#     )
#     logging.info("✅ Payload indexes ensured for 'client','stage', and 'filename'.")





# def get_distinct_payload_values(field_name, filter_obj=None):
#     """
#     Fetch distinct values of a payload field.
#     """
#     try:
#         response = qdrant_client.scroll(
#             collection_name=COLLECTION_NAME,
#             scroll_filter=filter_obj,
#             with_payload=[field_name],
#             limit=1000
#         )

#         values = set()

#         for point in response[0]:
#             payload = point.payload
#             if payload and field_name in payload:
#                 values.add(payload[field_name])

#         return sorted(list(values))

#     except Exception as e:
#         logging.error(f"❌ Error fetching distinct {field_name}: {e}")
#         return []
    
    

# # =====================================================
# # HELPER: GENERATE EMBEDDING
# # =====================================================

# def get_embedding(text):
#     """Generates embedding using Azure OpenAI."""
#     try:
#         response = aoai_client.embeddings.create(
#             model=EMBEDDING_MODEL_NAME,
#             input=text
#         )
#         return response.data[0].embedding
#     except Exception as e:
#         logging.error(f"❌ Azure Embedding Error: {e}")
#         return None




# # =====================================================
# # HELPER: QUERY REWRITING (Stage-Aware Strengthening)
# # =====================================================

# def rewrite_query(original_query: str, client_name: str, stage_name: str, document_name: str = None):

#     """
#     Rewrites user query to improve semantic retrieval accuracy.
#     Keeps intent same but strengthens context using client and stage.
#     """

#     try:
#         prompt = f"""
# You are a document retrieval optimization assistant.

# Guidelines:
# - Preserve the exact meaning.
# - Do NOT introduce assumptions.
# - Make the query more specific and document-focused.
# - Emphasize different aspects of the question
# - Include relevant semantic variations of important terms.
# - Emphasize details that would help distinguish between similar documents in the same stage.
# - Keep it concise and optimized for vector search.

# Client: {client_name}
# Stage: {stage_name}
# Document: {document_name if document_name else "All documents in this stage"}

# User Query:
# {original_query}

# Rewritten Query:
# """

#         response = aoai_client.chat.completions.create(
#             model="gpt-4o",   # use your deployed chat model name
#             messages=[{"role": "user", "content": prompt}],
#             temperature=0.2
#         )

#         rewritten = response.choices[0].message.content.strip()

#         logging.info(f"🔁 Rewritten Query: {rewritten}")

#         return rewritten

#     except Exception as e:
#         logging.error(f"❌ Query Rewriting Error: {e}")
#         return original_query  # fallback to original



# # =====================================================
# # Multi-Rewrite Function
# # =====================================================

# def generate_multiple_rewrites(original_query, client_name, stage_name, document_name=None):
#     """
#     Generates 3 semantically varied rewritten queries.
#     """

#     rewrites = []

#     # First rewrite (your existing strengthening logic)
#     rewrite1 = rewrite_query(original_query, client_name, stage_name, document_name)
#     rewrites.append(rewrite1)

#     # Second rewrite – focus on synonyms & terminology
#     rewrite2_prompt = f"""
# Rewrite the following question using alternative terminology and synonyms.
# Preserve exact meaning.

# Client: {client_name}
# Stage: {stage_name}
# Document: {document_name if document_name else "All documents"}

# Question:
# {original_query}
# """

#     response2 = aoai_client.chat.completions.create(
#         model="gpt-4o",
#         messages=[{"role": "user", "content": rewrite2_prompt}],
#         temperature=0.3
#     )

#     rewrite2 = response2.choices[0].message.content.strip()
#     rewrites.append(rewrite2)

#     # Third rewrite – expand conceptually
#     rewrite3_prompt = f"""
# Rewrite the question by expanding key concepts
# so it becomes more retrieval-friendly but keeps meaning identical.

# Question:
# {original_query}
# """

#     response3 = aoai_client.chat.completions.create(
#         model="gpt-4o",
#         messages=[{"role": "user", "content": rewrite3_prompt}],
#         temperature=0.3
#     )

#     rewrite3 = response3.choices[0].message.content.strip()
#     rewrites.append(rewrite3)

#         # Remove duplicates and empty rewrites
#     cleaned = []
#     seen = set()

#     for r in rewrites:
#         if r and r.strip().lower() not in seen and r.strip().lower() != original_query.strip().lower():
#             cleaned.append(r.strip())
#             seen.add(r.strip().lower())

#     return cleaned
    


# # =====================================================
# # RETRIEVAL FUNCTION
# # =====================================================
# def retrieve_top_chunks(
#     query: str,
#     client_name: str,
#     stage_name: str,
#     document_name: str = None,
#     top_k: int = 4
# ):
#     logging.info(f"🔍 Searching for client='{client_name}', stage='{stage_name}'")

#     # STEP 1: Generate multiple queries
#     rewritten_queries = generate_multiple_rewrites(
#         query, client_name, stage_name, document_name
#     )

#     all_queries = [query] + rewritten_queries

#     print("\nOriginal Query:", query)
#     print("Generated Queries:")
#     for i, q in enumerate(all_queries):
#         print(f"{i+1}. {q}")
#     print("-" * 60)

#     # STEP 2: Metadata Filter
#     must_conditions = [
#         FieldCondition(key="client", match=MatchValue(value=client_name)),
#         FieldCondition(key="stage", match=MatchValue(value=stage_name))
#     ]

#     if document_name:
#         must_conditions.append(
#             FieldCondition(key="filename", match=MatchValue(value=document_name))
#         )

#     filter_obj = Filter(must=must_conditions)

#     pooled_chunks = []

#     # STEP 3: Retrieve top 5 for each query
#     for q in all_queries:
#         embedding = get_embedding(q)
#         if not embedding:
#             continue

#         results = qdrant_client.query_points(
#             collection_name=COLLECTION_NAME,
#             query=embedding,
#             query_filter=filter_obj,
#             limit=5,
#             with_payload=True,
#             with_vectors=False   # 🔥 REQUIRED
#         )

#         pooled_chunks.extend(results.points)

#     if not pooled_chunks:
#         return []

#     # STEP 4: Remove duplicates (keep highest score version)
#     unique_chunks = {}

#     for chunk in pooled_chunks:
#         if chunk.id not in unique_chunks:
#             unique_chunks[chunk.id] = chunk
#         else:
#             # Keep the chunk with higher score
#             if chunk.score > unique_chunks[chunk.id].score:
#                 unique_chunks[chunk.id] = chunk

#     pooled_unique = list(unique_chunks.values())

#     # STEP 5: Final ranking using Qdrant cosine scores
#     # Qdrant already returns cosine similarity score,
#     # so we simply sort pooled results by score

#     reranked = sorted(
#         pooled_unique,
#         key=lambda x: x.score,
#         reverse=True
#     )

#     return reranked[:top_k]



# # =====================================================
# # CLI INTERFACE
# # =====================================================

# def chat():
#     print("\n Retrieval (ANN + Metadata Filter)\n")

#     # ===============================
#     # STEP 1: SELECT CLIENT
#     # ===============================

#     clients = get_distinct_payload_values("client")

#     if not clients:
#         print("❌ No clients found in database.")
#         return

#     print("\nSelect Client:")
#     for i, c in enumerate(clients, 1):
#         print(f"{i}. {c}")

#     try:
#         client_choice = int(input("Enter number: "))
#         client_name = clients[client_choice - 1]
#     except:
#         print("❌ Invalid selection.")
#         return

#     # ===============================
#     # STEP 2: SELECT STAGE
#     # ===============================

#     client_filter = Filter(
#         must=[FieldCondition(key="client", match=MatchValue(value=client_name))]
#     )

#     stages = get_distinct_payload_values("stage", client_filter)

#     if not stages:
#         print("❌ No stages found for this client.")
#         return

#     print("\nSelect Stage:")
#     for i, s in enumerate(stages, 1):
#         print(f"{i}. {s}")

#     try:
#         stage_choice = int(input("Enter number: "))
#         stage_name = stages[stage_choice - 1]
#     except:
#         print("❌ Invalid selection.")
#         return

#     # ===============================
#     # STEP 3: SELECT FILE (Optional)
#     # ===============================

#     stage_filter = Filter(
#         must=[
#             FieldCondition(key="client", match=MatchValue(value=client_name)),
#             FieldCondition(key="stage", match=MatchValue(value=stage_name))
#         ]
#     )

#     files = get_distinct_payload_values("filename", stage_filter)

#     print("\nSelect File (Optional):")
#     print("0. Search all files in this stage")

#     for i, f in enumerate(files, 1):
#         print(f"{i}. {f}")

#     try:
#         file_choice = int(input("Enter number: "))
#         if file_choice == 0:
#             document_name = None
#         else:
#             document_name = files[file_choice - 1]
#     except:
#         print("❌ Invalid selection.")
#         return

#     # ===============================
#     # STEP 4: ASK QUESTION
#     # ===============================

#     query = input("\n❓ Enter your question: ").strip()
#     if not query:
#         return

#     # ===============================
#     # STEP 5: RETRIEVE
#     # ===============================

#     results = retrieve_top_chunks(
#         query=query,
#         client_name=client_name,
#         stage_name=stage_name,
#         document_name=document_name,
#         top_k=4
#     )

#     print("\n📌 Top 4 Retrieved Chunks:\n")

#     if not results:
#         print("❌ No matching chunks found.")
#         return

#     avg_score = sum(hit.score for hit in results) / len(results)
#     print(f"\n🔎 Retrieval Confidence Score: {avg_score:.4f}")

#     for i, hit in enumerate(results):
#         payload = hit.payload
#         print(f"\n{'='*60}")
#         print(f"Chunk {i+1}")
#         print(f"Score: {hit.score:.4f}")
#         print(f"File: {payload.get('filename', 'N/A')}")
#         print(f"Page: {payload.get('page_number', 'N/A')}")
#         print(f"Summary: {payload.get('chunk_summary', 'N/A')}")
#         print(f"Content Preview:\n{payload.get('content', '')[:500]}...")
#         print(f"{'='*60}")



# # =====================================================
# # MAIN
# # =====================================================

# if __name__ == "__main__":
#     setup_qdrant()
#     ensure_payload_indexes()
#     chat()




    
    






# queryaugment+rerank



import os
import logging
from dotenv import load_dotenv
from openai import AzureOpenAI
from qdrant_client import QdrantClient
from sentence_transformers import CrossEncoder

from qdrant_client.models import (
    Filter,
    FieldCondition,
    MatchValue,
    VectorParams,
    Distance
)

# =====================================================
# CONFIGURATION
# =====================================================

load_dotenv()
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')

# Azure Config
AZURE_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
AZURE_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
# Ensure this matches your Azure model deployment name (e.g., "text-embedding-ada-002")
EMBEDDING_MODEL_NAME = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT") 

# Qdrant Config
QDRANT_URL = os.getenv("QDRANT_URL")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
COLLECTION_NAME = os.getenv("Collection_name")

#rerank model
RERANK_MODEL_NAME = os.getenv("reranker_model")

reranker_model = CrossEncoder(RERANK_MODEL_NAME)




# =====================================================
# INITIALIZE CLIENTS
# =====================================================

# 1. Initialize Azure OpenAI Client
aoai_client = AzureOpenAI(
    api_key=AZURE_API_KEY,
    azure_endpoint=AZURE_ENDPOINT,
    api_version="2024-02-15-preview"
)

# 2. Initialize Qdrant Client
qdrant_client = QdrantClient(
    url=QDRANT_URL,
    api_key=QDRANT_API_KEY
)



# =====================================================
# SETUP
# =====================================================

def setup_qdrant():
    """Ensure collection exists."""
    if not qdrant_client.collection_exists(collection_name=COLLECTION_NAME):
        qdrant_client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(
                size=1536,  # 1536 for text-embedding-ada-002
                distance=Distance.COSINE
            )
        )



def ensure_payload_indexes():
    """Create payload indexes for metadata filtering (Speed Optimization)."""
    # Index for 'client'
    qdrant_client.create_payload_index(
        collection_name=COLLECTION_NAME,
        field_name="client",
        field_schema="keyword" # 'keyword' is best for exact string matches
    )
    
    # Index for 'stage'
    qdrant_client.create_payload_index(
        collection_name=COLLECTION_NAME,
        field_name="stage",
        field_schema="keyword"
    )

    # Index for 'filename'
    qdrant_client.create_payload_index(
        collection_name=COLLECTION_NAME,
        field_name="filename",
        field_schema="keyword"
    )
    logging.info("✅ Payload indexes ensured for 'client','stage', and 'filename'.")





def get_distinct_payload_values(field_name, filter_obj=None):
    """
    Fetch distinct values of a payload field.
    """
    try:
        response = qdrant_client.scroll(
            collection_name=COLLECTION_NAME,
            scroll_filter=filter_obj,
            with_payload=[field_name],
            limit=1000
        )

        values = set()

        for point in response[0]:
            payload = point.payload
            if payload and field_name in payload:
                values.add(payload[field_name])

        return sorted(list(values))

    except Exception as e:
        logging.error(f"❌ Error fetching distinct {field_name}: {e}")
        return []
    
    

# =====================================================
# HELPER: GENERATE EMBEDDING
# =====================================================

def get_embedding(text):
    """Generates embedding using Azure OpenAI."""
    try:
        response = aoai_client.embeddings.create(
            model=EMBEDDING_MODEL_NAME,
            input=text
        )
        return response.data[0].embedding
    except Exception as e:
        logging.error(f"❌ Azure Embedding Error: {e}")
        return None




# =====================================================
# HELPER: QUERY REWRITING (Stage-Aware Strengthening)
# =====================================================

def rewrite_query(original_query: str, client_name: str, stage_name: str, document_name: str = None):

    """
    Rewrites user query to improve semantic retrieval accuracy.
    Keeps intent same but strengthens context using client and stage.
    """

    try:
        prompt = f"""
You are a document retrieval optimization assistant.

Guidelines:
- Preserve the exact meaning.
- Do NOT introduce assumptions.
- Make the query more specific and document-focused.
- Emphasize different aspects of the question
- Include relevant semantic variations of important terms.
- Emphasize details that would help distinguish between similar documents in the same stage.
- Keep it concise and optimized for vector search.

Client: {client_name}
Stage: {stage_name}
Document: {document_name if document_name else "All documents in this stage"}

User Query:
{original_query}

Rewritten Query:
"""

        response = aoai_client.chat.completions.create(
            model="gpt-4o",   # use your deployed chat model name
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2
        )

        rewritten = response.choices[0].message.content.strip()

        logging.info(f"🔁 Rewritten Query: {rewritten}")

        return rewritten

    except Exception as e:
        logging.error(f"❌ Query Rewriting Error: {e}")
        return original_query  # fallback to original



# =====================================================
# Multi-Rewrite Function
# =====================================================

def generate_multiple_rewrites(original_query, client_name, stage_name, document_name=None):
    """
    Generates 3 semantically varied rewritten queries.
    """

    rewrites = []

    # First rewrite (your existing strengthening logic)
    rewrite1 = rewrite_query(original_query, client_name, stage_name, document_name)
    rewrites.append(rewrite1)

    # Second rewrite – focus on synonyms & terminology
    rewrite2_prompt = f"""
Rewrite the following question using alternative terminology and synonyms.
Preserve exact meaning.

Client: {client_name}
Stage: {stage_name}
Document: {document_name if document_name else "All documents"}

Question:
{original_query}
"""

    response2 = aoai_client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": rewrite2_prompt}],
        temperature=0.3
    )

    rewrite2 = response2.choices[0].message.content.strip()
    rewrites.append(rewrite2)

    # Third rewrite – expand conceptually
    rewrite3_prompt = f"""
Rewrite the question by expanding key concepts
so it becomes more retrieval-friendly but keeps meaning identical.

Question:
{original_query}
"""

    response3 = aoai_client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": rewrite3_prompt}],
        temperature=0.3
    )

    rewrite3 = response3.choices[0].message.content.strip()
    rewrites.append(rewrite3)

        # Remove duplicates and empty rewrites
    cleaned = []
    seen = set()

    for r in rewrites:
        if r and r.strip().lower() not in seen and r.strip().lower() != original_query.strip().lower():
            cleaned.append(r.strip())
            seen.add(r.strip().lower())

    return cleaned
    


# =====================================================
# RETRIEVAL FUNCTION
# =====================================================
def retrieve_top_chunks(
    query: str,
    client_name: str,
    stage_name: str,
    document_name: str = None,
    top_k: int = 4,
    top_per_query: int = 8,
    max_candidates: int = 30
):
    logging.info(f"🔍 Searching for client='{client_name}', stage='{stage_name}'")

    # STEP 1: Generate multiple queries (query augmentation)
    rewritten_queries = generate_multiple_rewrites(query, client_name, stage_name, document_name)
    all_queries = [query] + rewritten_queries

    # STEP 2: Metadata Filter
    must_conditions = [
        FieldCondition(key="client", match=MatchValue(value=client_name)),
        FieldCondition(key="stage", match=MatchValue(value=stage_name))
    ]
    if document_name:
        must_conditions.append(FieldCondition(key="filename", match=MatchValue(value=document_name)))
    filter_obj = Filter(must=must_conditions)

    pooled_chunks = []

    # STEP 3: Retrieve top N per query
    for q in all_queries:
        embedding = get_embedding(q)
        if not embedding:
            continue

        results = qdrant_client.query_points(
            collection_name=COLLECTION_NAME,
            query=embedding,
            query_filter=filter_obj,
            limit=top_per_query,
            with_payload=True,
            with_vectors=False
        )
        pooled_chunks.extend(results.points)

    if not pooled_chunks:
        return []

    # STEP 4: Deduplicate
    unique_chunks = {}
    for chunk in pooled_chunks:
        if chunk.id not in unique_chunks:
            unique_chunks[chunk.id] = chunk
        else:
            if chunk.score > unique_chunks[chunk.id].score:
                unique_chunks[chunk.id] = chunk

    pooled_unique = list(unique_chunks.values())

    # STEP 5: Keep top candidates by cosine similarity
    top_candidates = sorted(
        pooled_unique,
        key=lambda x: x.score,
        reverse=True
    )[:max_candidates]

    # STEP 6: Rerank using CrossEncoder (original query only)
    rerank_input = [
        (query, chunk.payload.get("content", ""))
        for chunk in top_candidates
    ]

    rerank_scores = reranker_model.predict(rerank_input, batch_size=16)

    # STEP 7: Combine chunks with rerank scores
    reranked = sorted(
        zip(top_candidates, rerank_scores),
        key=lambda x: x[1],
        reverse=True
    )

    # Extract only chunks
    final_top = [item[0] for item in reranked[:top_k]]

    return final_top


# =====================================================
# CLI INTERFACE
# =====================================================

def chat():
    print("\n Retrieval (ANN + Metadata Filter)\n")

    # ===============================
    # STEP 1: SELECT CLIENT
    # ===============================

    clients = get_distinct_payload_values("client")

    if not clients:
        print("❌ No clients found in database.")
        return

    print("\nSelect Client:")
    for i, c in enumerate(clients, 1):
        print(f"{i}. {c}")

    try:
        client_choice = int(input("Enter number: "))
        client_name = clients[client_choice - 1]
    except:
        print("❌ Invalid selection.")
        return

    # ===============================
    # STEP 2: SELECT STAGE
    # ===============================

    client_filter = Filter(
        must=[FieldCondition(key="client", match=MatchValue(value=client_name))]
    )

    stages = get_distinct_payload_values("stage", client_filter)

    if not stages:
        print("❌ No stages found for this client.")
        return

    print("\nSelect Stage:")
    for i, s in enumerate(stages, 1):
        print(f"{i}. {s}")

    try:
        stage_choice = int(input("Enter number: "))
        stage_name = stages[stage_choice - 1]
    except:
        print("❌ Invalid selection.")
        return

    # ===============================
    # STEP 3: SELECT FILE (Optional)
    # ===============================

    stage_filter = Filter(
        must=[
            FieldCondition(key="client", match=MatchValue(value=client_name)),
            FieldCondition(key="stage", match=MatchValue(value=stage_name))
        ]
    )

    files = get_distinct_payload_values("filename", stage_filter)

    print("\nSelect File (Optional):")
    print("0. Search all files in this stage")

    for i, f in enumerate(files, 1):
        print(f"{i}. {f}")

    try:
        file_choice = int(input("Enter number: "))
        if file_choice == 0:
            document_name = None
        else:
            document_name = files[file_choice - 1]
    except:
        print("❌ Invalid selection.")
        return

    # ===============================
    # STEP 4: ASK QUESTION
    # ===============================

    query = input("\n❓ Enter your question: ").strip()
    if not query:
        return

    # ===============================
    # STEP 5: RETRIEVE
    # ===============================

    results = retrieve_top_chunks(
        query=query,
        client_name=client_name,
        stage_name=stage_name,
        document_name=document_name,
        top_k=4
    )

    print("\n📌 Top 4 Retrieved Chunks:\n")

    if not results:
        print("❌ No matching chunks found.")
        return

    avg_score = sum(hit.score for hit in results) / len(results)
    print(f"\n🔎 Retrieval Confidence Score: {avg_score:.4f}")

    for i, hit in enumerate(results):
        payload = hit.payload
        print(f"\n{'='*60}")
        print(f"Chunk {i+1}")
        print(f"Score: {hit.score:.4f}")
        print(f"File: {payload.get('filename', 'N/A')}")
        print(f"Page: {payload.get('page_number', 'N/A')}")
        print(f"Summary: {payload.get('chunk_summary', 'N/A')}")
        print(f"Content Preview:\n{payload.get('content', '')[:500]}...")
        print(f"{'='*60}")



# =====================================================
# MAIN
# =====================================================

if __name__ == "__main__":
    setup_qdrant()
    ensure_payload_indexes()
    chat()




    
    




















