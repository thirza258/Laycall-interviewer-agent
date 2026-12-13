import logging
import tempfile
from datetime import timedelta
from pathlib import Path
from minio import Minio
from minio.error import S3Error
from app.core.config import get_settings

logger = logging.getLogger(__name__)

class MinIOClient:
    _instance: Minio | None = None
    
    @classmethod
    def get_client(cls) -> Minio:
        """Get or create the MinIO client instance (singleton pattern)."""
        if cls._instance is None:
            settings = get_settings()
            if not settings.MINIO_ENDPOINT:
                raise RuntimeError(
                    "Object storage is not configured: set MINIO_ENDPOINT, "
                    "MINIO_ACCESS_KEY and MINIO_SECRET_KEY to enable resume uploads."
                )
            cls._instance = Minio(
                endpoint=settings.MINIO_ENDPOINT,
                access_key=settings.MINIO_ACCESS_KEY,
                secret_key=settings.MINIO_SECRET_KEY,
                secure=settings.MINIO_SECURE
            )
            # Ensure bucket exists
            try:
                cls._ensure_bucket_exists(settings.MINIO_BUCKET)
            except Exception:
                cls._instance = None
                raise
        return cls._instance
    
    @classmethod
    def _ensure_bucket_exists(cls, bucket_name: str) -> None:
        """Create bucket if it doesn't exist."""
        client = cls.get_client()
        try:
            if not client.bucket_exists(bucket_name):
                client.make_bucket(bucket_name)
                logger.info(f"Created MinIO bucket: {bucket_name}")
            else:
                # A resume bucket must never be anonymously readable. Remove
                # any public policy left by an older deployment.
                try:
                    client.delete_bucket_policy(bucket_name)
                    logger.info("Removed public policy from MinIO bucket %s", bucket_name)
                except S3Error as policy_error:
                    if getattr(policy_error, "code", "") not in {"NoSuchBucketPolicy", "NoSuchPolicy"}:
                        logger.debug("No public bucket policy to remove: %s", policy_error)
        except S3Error as e:
            logger.error(f"Failed to create MinIO bucket {bucket_name}: {e}")
            raise
    
    @classmethod
    def upload_file(
        cls,
        file_path: str | Path,
        object_name: str,
        bucket: str | None = None,
        content_type: str | None = None
    ) -> str:
        """
        Upload a file to MinIO.
        Returns the public URL of the uploaded object.
        """
        settings = get_settings()
        bucket = bucket or settings.MINIO_BUCKET
        client = cls.get_client()
        
        try:
            client.fput_object(
                bucket_name=bucket,
                object_name=object_name,
                file_path=str(file_path),
                content_type=content_type
            )
            
            # Public URLs are disabled for this private bucket. Callers must
            # use presigned_get_url after an authorization check.
            return ""
            
        except S3Error as e:
            logger.error(f"Failed to upload {object_name} to MinIO: {e}")
            raise
    
    @classmethod
    def upload_fileobj(
        cls,
        file_obj,
        object_name: str,
        file_size: int,
        bucket: str | None = None,
        content_type: str | None = None
    ) -> str:
        """
        Upload a file-like object to MinIO (for in-memory uploads).
        Returns the public URL of the uploaded object.
        """
        settings = get_settings()
        bucket = bucket or settings.MINIO_BUCKET
        client = cls.get_client()
        
        try:
            client.put_object(
                bucket_name=bucket,
                object_name=object_name,
                data=file_obj,
                length=file_size,
                content_type=content_type
            )
            
            # Public URLs are disabled for this private bucket. Callers must
            # use presigned_get_url after an authorization check.
            return ""
            
        except S3Error as e:
            logger.error(f"Failed to upload {object_name} to MinIO: {e}")
            raise
    
    @classmethod
    def download_to_temp(cls, object_name: str, bucket: str | None = None) -> str:
        """
        Download a file from MinIO to a temporary file.
        Returns the path to the temporary file (caller should clean up).
        """
        settings = get_settings()
        bucket = bucket or settings.MINIO_BUCKET
        client = cls.get_client()
        
        # Create temp file with original extension
        ext = Path(object_name).suffix or ".tmp"
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
        temp_path = temp_file.name
        temp_file.close()
        
        try:
            client.fget_object(
                bucket_name=bucket,
                object_name=object_name,
                file_path=temp_path
            )
            return temp_path
        except Exception as e:
            logger.error(f"Failed to download {object_name} from MinIO: {e}")
            Path(temp_path).unlink(missing_ok=True)
            raise
    
    @classmethod
    def get_object_url(cls, object_name: str, bucket: str | None = None) -> str:
        """Public object URLs are disabled for this private bucket."""
        raise RuntimeError(
            "Public object URLs are disabled. Use presigned_get_url() after an "
            "authorization check."
        )

    @classmethod
    def presigned_get_url(cls, object_name: str, *, expires_seconds: int = 300,
                          bucket: str | None = None) -> str:
        """Create a short-lived, signed download URL for one private object."""
        settings = get_settings()
        bucket = bucket or settings.MINIO_BUCKET
        client = cls.get_client()
        return client.presigned_get_object(
            bucket_name=bucket,
            object_name=object_name,
            expires=timedelta(seconds=max(30, min(expires_seconds, 3600))),
        )

    @classmethod
    def delete_object(cls, object_name: str, bucket: str | None = None) -> None:
        settings = get_settings()
        bucket = bucket or settings.MINIO_BUCKET
        client = cls.get_client()
        try:
            client.remove_object(bucket, object_name)
        except S3Error as e:
            # A missing object is already in the desired state.
            if getattr(e, "code", "") not in {"NoSuchKey", "NoSuchObject"}:
                raise
            logger.info("Object %s was already absent from bucket %s", object_name, bucket)

    @classmethod
    def download_bytes(cls, object_name: str, bucket: str | None = None) -> bytes:
        settings = get_settings()
        bucket = bucket or settings.MINIO_BUCKET
        client = cls.get_client()
        response = client.get_object(bucket, object_name)
        try:
            return response.read()
        finally:
            response.close()
            release = getattr(response, "release_conn", None)
            if release:
                release()
