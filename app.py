

# uppdated for new embedding model:

import os
import logging
from dotenv import load_dotenv
from openai import AzureOpenAI
from qdrant_client import QdrantClient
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
    logging.info("✅ Payload indexes ensured for 'client' and 'stage'.")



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
# RETRIEVAL FUNCTION
# =====================================================

def retrieve_top_chunks(
    query: str,
    client_name: str,
    stage_name: str,
    top_k: int = 4
):
    logging.info(f"🔍 Searching for client='{client_name}', stage='{stage_name}'")

    # STEP 1: Generate Query Embedding
    query_embedding = get_embedding(query)
    if not query_embedding:
        return []

    # STEP 2: Metadata Filter
    filter_obj = Filter(
        must=[
            FieldCondition(key="client", match=MatchValue(value=client_name)),
            FieldCondition(key="stage", match=MatchValue(value=stage_name))
        ]
    )

    # STEP 3: ANN Vector Search (Using query_points instead of search)
    try:
        search_results = qdrant_client.query_points(
            collection_name=COLLECTION_NAME,
            query=query_embedding,  # Pass the vector here
            query_filter=filter_obj,
            limit=top_k,
            with_payload=True
        )
        
        # query_points returns an object with a .points attribute
        return search_results.points

    except AttributeError:
        # Fallback for very old versions (just in case)
        return qdrant_client.search(
            collection_name=COLLECTION_NAME,
            query_vector=query_embedding,
            query_filter=filter_obj,
            limit=top_k,
            with_payload=True
        )



# =====================================================
# CLI INTERFACE
# =====================================================

def enterprise_chat():
    print("\n🟢 Enterprise Retrieval (ANN + Metadata Filter)\n")

    client_name = input("🏢 Enter client name: ").strip()
    if not client_name: return

    stage_name = input("📌 Enter stage name: ").strip()
    if not stage_name: return

    query = input("❓ Enter your question: ").strip()
    if not query: return

    try:
        results = retrieve_top_chunks(
            query=query,
            client_name=client_name,
            stage_name=stage_name,
            top_k=4
        )

        print("\n📌 Top 4 Retrieved Chunks:\n")

        if not results:
            print("❌ No matching chunks found.")
            return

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
            
    except Exception as e:
        print(f"❌ Error during retrieval: {e}")
        logging.error(e)



# =====================================================
# MAIN
# =====================================================

if __name__ == "__main__":
    setup_qdrant()
    ensure_payload_indexes()
    enterprise_chat()
    













