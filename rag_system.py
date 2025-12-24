import os
import json
import pickle
from typing import List, Tuple, Dict, Any, Optional
from pathlib import Path
import numpy as np
from datetime import datetime

try:
    import chromadb
    from chromadb.config import Settings
except ImportError:
    raise ImportError("chromadb required. Install: pip install chroma-db")

from openai import OpenAI
from app.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

class EmbeddingProvider:
    """Handles text embeddings using OpenAI"""
    
    def __init__(self):
        if not settings.OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY not configured")
        self.client = OpenAI(api_key=settings.OPENAI_API_KEY)
        self.model = "text-embedding-3-small"
        self.cache = {}
        
    def embed(self, text: str) -> List[float]:
        """Get embedding for text"""
        # Use cache to reduce API calls
        if text in self.cache:
            return self.cache[text]
            
        try:
            response = self.client.embeddings.create(
                model=self.model,
                input=text.replace("\n", " ")
            )
            embedding = response.data[0].embedding
            self.cache[text] = embedding
            return embedding
        except Exception as e:
            logger.error(f"Embedding generation failed: {e}")
            # Return zero vector as fallback
            return [0.0] * 1536
    
    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Get embeddings for multiple texts efficiently"""
        embeddings = []
        uncached = []
        indices = []
        
        # Separate cached and uncached
        for i, text in enumerate(texts):
            if text in self.cache:
                embeddings.append(self.cache[text])
            else:
                uncached.append(text)
                indices.append(i)
        
        # Batch embed uncached texts
        if uncached:
            try:
                response = self.client.embeddings.create(
                    model=self.model,
                    input=[t.replace("\n", " ") for t in uncached]
                )
                for idx, emb_data in enumerate(response.data):
                    embedding = emb_data.embedding
                    self.cache[uncached[idx]] = embedding
            except Exception as e:
                logger.error(f"Batch embedding failed: {e}")
        
        return embeddings

class RAGSystem:
    """Retrieval-Augmented Generation system with vector database"""
    
    def __init__(self):
        self.embedding_provider = EmbeddingProvider()
        self.db_path = Path(settings.VECTOR_DB_PATH)
        self.db_path.mkdir(parents=True, exist_ok=True)
        
        # Initialize Chroma
        self.client = chromadb.PersistentClient(
            path=str(self.db_path),
            settings=Settings(
                allow_reset=True,
                anonymized_telemetry=False
            )
        )
        
        # Create collection
        self.collection = self.client.get_or_create_collection(
            name="ecommerce_support",
            metadata={"hnsw:space": "cosine"}
        )
        
        self.chunk_size = settings.CHUNK_SIZE
        self.chunk_overlap = settings.CHUNK_OVERLAP
        self.metadata_store = {}
        
    def chunk_text(self, text: str, source: str) -> List[Dict[str, str]]:
        """Split text into overlapping chunks"""
        chunks = []
        sentences = text.split('. ')
        
        current_chunk = []
        current_length = 0
        
        for sentence in sentences:
            sentence = sentence.strip() + '. '
            
            if current_length + len(sentence) > self.chunk_size:
                if current_chunk:
                    chunk_text = ' '.join(current_chunk)
                    chunks.append({
                        'text': chunk_text,
                        'source': source,
                        'length': len(chunk_text)
                    })
                
                # Keep overlap
                overlap_sentences = int(len(current_chunk) * 0.2)
                current_chunk = current_chunk[-overlap_sentences:] if overlap_sentences > 0 else []
                current_length = sum(len(s) for s in current_chunk)
            
            current_chunk.append(sentence)
            current_length += len(sentence)
        
        # Add final chunk
        if current_chunk:
            chunks.append({
                'text': ' '.join(current_chunk),
                'source': source,
                'length': len(' '.join(current_chunk))
            })
        
        return chunks
    
    def add_documents(self, documents: Dict[str, str]):
        """Add documents to vector store
        
        Args:
            documents: Dict of {source_name: document_text}
        """
        all_chunks = []
        chunk_ids = []
        embeddings = []
        metadatas = []
        
        for source, content in documents.items():
            chunks = self.chunk_text(content, source)
            
            for i, chunk in enumerate(chunks):
                chunk_id = f"{source}_{i}"
                chunk_ids.append(chunk_id)
                all_chunks.append(chunk['text'])
                metadatas.append({
                    'source': source,
                    'chunk_index': i,
                    'timestamp': datetime.utcnow().isoformat()
                })
        
        # Embed all chunks
        embeddings = self.embedding_provider.embed_batch(all_chunks)
        
        # Add to collection
        self.collection.upsert(
            ids=chunk_ids,
            embeddings=embeddings,
            documents=all_chunks,
            metadatas=metadatas
        )
        
        logger.info(f"Added {len(chunk_ids)} chunks to vector store")
        return len(chunk_ids)
    
    def retrieve(self, query: str, k: int = None) -> List[Dict[str, Any]]:
        """Retrieve relevant documents using semantic search
        
        Args:
            query: User query
            k: Number of results (default from config)
            
        Returns:
            List of relevant documents with scores
        """
        if k is None:
            k = settings.TOP_K_RETRIEVAL
        
        # Embed query
        query_embedding = self.embedding_provider.embed(query)
        
        # Search
        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=k
        )
        
        # Parse results
        retrieved = []
        if results['documents'] and len(results['documents']) > 0:
            for i, doc in enumerate(results['documents'][0]):
                score = 1 - (results['distances'][0][i] / 2)  # Convert distance to similarity
                
                # Apply threshold
                if score < settings.SIMILARITY_THRESHOLD:
                    continue
                
                retrieved.append({
                    'content': doc,
                    'source': results['metadatas'][0][i]['source'],
                    'score': score,
                    'chunk_index': results['metadatas'][0][i].get('chunk_index', 0)
                })
        
        return sorted(retrieved, key=lambda x: x['score'], reverse=True)
    
    def build_context(self, query: str, k: int = None) -> Tuple[str, List[str]]:
        """Build context string from retrieved documents
        
        Returns:
            Tuple of (context_text, source_list)
        """
        retrieved = self.retrieve(query, k)
        
        context_parts = []
        sources = set()
        
        for item in retrieved:
            context_parts.append(f"[From {item['source']}]\n{item['content']}")
            sources.add(item['source'])
        
        context = "\n\n".join(context_parts)
        
        if not context:
            context = "No relevant information found in knowledge base."
        
        return context, list(sources)
    
    def clear(self):
        """Clear vector store"""
        self.client.reset()
        logger.info("Vector store cleared")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get statistics about the vector store"""
        count = self.collection.count()
        return {
            'total_documents': count,
            'embedding_model': 'text-embedding-3-small',
            'chunk_size': self.chunk_size,
            'chunk_overlap': self.chunk_overlap,
            'db_path': str(self.db_path)
        }
