import os
import logging
from dotenv import load_dotenv
from azure.storage.blob import BlobServiceClient

# Config
load_dotenv()
STORAGE_CONNECTION_STRING = os.getenv("AzureWebJobsStorage")
SOURCE_CONTAINER = os.getenv("Source_container")

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')

def reset_blobs():
    if not STORAGE_CONNECTION_STRING or not SOURCE_CONTAINER:
        logging.error("❌ Missing environment variables. Check .env file.")
        return

    try:
        blob_service = BlobServiceClient.from_connection_string(STORAGE_CONNECTION_STRING)
        container_client = blob_service.get_container_client(SOURCE_CONTAINER)
        
        # List all blobs
        blobs = container_client.list_blobs(include=['metadata'])
        
        logging.info(f"♻️  Scanning container '{SOURCE_CONTAINER}' to reset metadata...")
        
        count = 0
        for blob in blobs:
            # Skip folders or zero-byte files
            if blob.size == 0: continue
            
            # Check if it has the 'processed' tag
            if blob.metadata and blob.metadata.get('processed'):
                blob_client = container_client.get_blob_client(blob.name)
                
                # Clear the metadata dict
                blob_client.set_blob_metadata(metadata={})
                logging.info(f"🔄 Resetting: {blob.name}")
                count += 1
            else:
                # Optional: Log files that didn't need resetting
                # logging.info(f"⏭️  Already clean: {blob.name}")
                pass

        logging.info(f"✅ DONE. Successfully reset {count} files.")
        logging.info("🚀 You can now run 'python base_function.py' to process everything.")

    except Exception as e:
        logging.error(f"❌ Error: {e}")

if __name__ == "__main__":
    reset_blobs()