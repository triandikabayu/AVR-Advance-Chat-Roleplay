import logging
from typing import Optional

import chromadb
from chromadb.config import Settings as ChromaSettings

logger = logging.getLogger(__name__)


class LongTermMemory:
    """Vector Database untuk long-term memory menggunakan ChromaDB.

    Menyimpan ringkasan percakapan sebagai embeddings dan
    memungkinkan pencarian semantik (RAG).
    """

    def __init__(self, persist_directory: str = "./chroma_db"):
        self.persist_directory = persist_directory

        self._client = chromadb.PersistentClient(
            path=persist_directory,
            settings=ChromaSettings(anonymized_telemetry=False),
        )

        # Satu collection per channel — atau bisa global dengan filter channel_id
        self._collection = self._client.get_or_create_collection(
            name="conversation_memories",
            metadata={"hnsw:space": "cosine"},
        )

        logger.info(f"LongTermMemory initialized at {persist_directory}")

    def store_summary(
        self,
        channel_id: str,
        summary_text: str,
        message_count: int = 0,
        metadata: Optional[dict] = None,
    ) -> str:
        """Simpan ringkasan percakapan ke Vector DB."""
        entry_id = f"{channel_id}_{self._collection.count() + 1}"

        meta = {
            "channel_id": channel_id,
            "message_count": message_count,
            "type": "conversation_summary",
        }
        if metadata:
            meta.update(metadata)

        self._collection.add(
            documents=[summary_text],
            metadatas=[meta],
            ids=[entry_id],
        )

        logger.info(f"Stored memory '{entry_id}' ({message_count} messages)")
        return entry_id

    def query_memories(
        self,
        channel_id: str,
        query: str,
        n_results: int = 5,
    ) -> list[dict]:
        """Cari memori relevan berdasarkan query semantik.

        Returns list of dict: [{id, document, metadata, distance}, ...]
        """
        if self._collection.count() == 0:
            return []

        results = self._collection.query(
            query_texts=[query],
            n_results=n_results,
            where={"channel_id": channel_id},
        )

        memories = []
        if results["ids"] and results["ids"][0]:
            for i, doc_id in enumerate(results["ids"][0]):
                memories.append({
                    "id": doc_id,
                    "document": results["documents"][0][i],
                    "metadata": results["metadatas"][0][i],
                    "distance": results["distances"][0][i] if results.get("distances") else 0,
                })

        return memories

    def count_by_channel(self, channel_id: str) -> int:
        """Hitung jumlah memori untuk channel tertentu."""
        results = self._collection.get(where={"channel_id": channel_id})
        return len(results["ids"]) if results and results["ids"] else 0

    def total_count(self) -> int:
        return self._collection.count()

    def delete_channel_memories(self, channel_id: str) -> int:
        """Hapus semua memori untuk channel tertentu."""
        results = self._collection.get(where={"channel_id": channel_id})
        ids = results["ids"]
        if ids:
            self._collection.delete(ids=ids)
            logger.info(f"Deleted {len(ids)} memories for channel {channel_id}")
        return len(ids)

    def health_check(self) -> bool:
        """Cek apakah ChromaDB berfungsi."""
        try:
            self._collection.count()
            return True
        except Exception as e:
            logger.warning(f"ChromaDB health check failed: {e}")
            return False
