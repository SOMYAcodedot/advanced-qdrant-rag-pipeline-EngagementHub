


# uppdated with reranking model:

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
# RETRIEVAL FUNCTION (Cosine + Reranking)
# =====================================================

# 1. Define a simple wrapper class to hold the result + new score
class RerankedResult:
    def __init__(self, payload, score):
        self.payload = payload
        self.rerank_score = score

def retrieve_top_chunks(
    query: str,
    client_name: str,
    stage_name: str,
    document_name: str = None,
    vector_top_k: int = 20,   
    final_top_k: int = 4      
):
    logging.info(f"🔍 Searching for client='{client_name}', stage='{stage_name}'")

    # STEP 1: Embed Query
    query_embedding = get_embedding(query)

    if not query_embedding:
        logging.error("❌ Query embedding failed.")
        return []

    # STEP 2: Metadata Filter
    must_conditions = [
        FieldCondition(key="client", match=MatchValue(value=client_name)),
        FieldCondition(key="stage", match=MatchValue(value=stage_name))
    ]

    if document_name:
        must_conditions.append(
            FieldCondition(key="filename", match=MatchValue(value=document_name))
        )

    filter_obj = Filter(must=must_conditions)

    # STEP 3: Cosine Similarity Search (Initial Retrieval)
    results = qdrant_client.query_points(
        collection_name=COLLECTION_NAME,
        query=query_embedding,
        query_filter=filter_obj,
        limit=vector_top_k,
        with_payload=True,
        with_vectors=False
    )

    pooled_chunks = results.points

    # SAFETY CHECK
    if not pooled_chunks:
        return []

    # STEP 5: Reranking using Cross-Encoder
    pairs = []
    valid_chunks = []

    for chunk in pooled_chunks:
        content = chunk.payload.get("content", "")
        if content.strip():
            pairs.append((query, content))
            valid_chunks.append(chunk)

    if not pairs:
        return []

    rerank_scores = reranker_model.predict(pairs, batch_size=16)

    # --- FIX STARTS HERE ---
    # Create a list of new objects instead of modifying the Qdrant objects
    reranked_results = []
    
    for chunk, score in zip(valid_chunks, rerank_scores):
        # Create new wrapper object
        result_obj = RerankedResult(chunk.payload, float(score))
        reranked_results.append(result_obj)

    # Sort by rerank score
    reranked_results = sorted(
        reranked_results,
        key=lambda x: x.rerank_score,
        reverse=True
    )
    # --- FIX ENDS HERE ---

    # Return only top N chunks
    return reranked_results[:final_top_k]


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
    vector_top_k=20,   # first-stage retrieval size
    final_top_k=4      # final reranked results
)

    print("\n📌 Top 4 Retrieved Chunks:\n")

    if not results:
        print("❌ No matching chunks found.")
        return

    avg_score = sum(hit.rerank_score for hit in results) / len(results)
    print(f"\n🔎 Retrieval Confidence Score: {avg_score:.4f}")

    for i, hit in enumerate(results):
        payload = hit.payload
        print(f"\n{'='*60}")
        print(f"Chunk {i+1}")
        print(f"Score: {hit.rerank_score:.4f}")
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




    
    



