import { useRef, useState } from 'react';
import * as api from '../api';
import { Card, Empty, Notice, PageHeader, Spinner, buttonClass, formatDate, ghostButtonClass, useAsync } from './ui';

export default function ResumeLibrary() {
  const inputRef = useRef(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [message, setMessage] = useState(null);
  const resumes = useAsync(() => api.listResumes({ page_size: 100 }), []);

  async function upload(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const result = await api.uploadResume(file);
      setMessage(result.questions_generated
        ? `Uploaded. ${result.questions_generated} interview questions were generated.`
        : 'Resume uploaded to your private library.');
      resumes.reload();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
      if (inputRef.current) inputRef.current.value = '';
    }
  }

  async function download(resume) {
    setError(null);
    try {
      const data = await api.downloadResume(resume.id);
      window.open(data.url, '_blank', 'noopener,noreferrer');
    } catch (err) {
      setError(err.message);
    }
  }

  async function remove(resume) {
    if (!window.confirm(`Delete ${resume.filename || 'this resume'}? Stored files are removed; interview reports are kept.`)) return;
    setError(null);
    try {
      await api.deleteResume(resume.id);
      resumes.reload();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div>
      <PageHeader
        title="Resume library"
        description="Files are stored privately. Downloads use short-lived signed links generated only for you."
        actions={<>
          <input ref={inputRef} id="resume-upload" type="file" accept=".pdf,.docx,.txt" className="sr-only" onChange={upload} disabled={busy} />
          <label htmlFor="resume-upload" className={`${buttonClass} cursor-pointer ${busy ? 'opacity-50' : ''}`}>{busy ? 'Uploading…' : 'Upload resume'}</label>
        </>}
      />
      {error && <div className="mb-4"><Notice>{error}</Notice></div>}
      {message && <div className="mb-4"><Notice kind="success">{message}</Notice></div>}

      {resumes.loading ? <Spinner /> : resumes.error ? <Notice>{resumes.error}</Notice> : resumes.data?.items?.length ? (
        <div className="space-y-3">
          {resumes.data.items.map((resume) => (
            <Card key={resume.id} className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="font-semibold text-white">{resume.filename || `Resume #${resume.id}`}</p>
                <p className="mt-1 text-xs text-[#8f8f8f]">
                  {formatDate(resume.created_at)} · {resume.size_bytes ? `${Math.ceil(resume.size_bytes / 1024)} KB` : 'size unknown'}
                  {resume.interview_id ? ` · interview #${resume.interview_id}` : ' · standalone'}
                </p>
              </div>
              <div className="flex gap-2">
                <button className={ghostButtonClass} onClick={() => download(resume)}>Download</button>
                <button className={`${ghostButtonClass} text-red-300`} onClick={() => remove(resume)}>Delete</button>
              </div>
            </Card>
          ))}
        </div>
      ) : <Empty>No resumes yet. Upload a PDF, DOCX or UTF-8 TXT file to get started.</Empty>}

      <div className="mt-6"><Notice kind="info">
        Accepted formats: PDF with selectable text, DOCX, and UTF-8 TXT. Maximum size 10 MB.
        Uploads are checked for malicious signatures and decompression bombs.
      </Notice></div>
    </div>
  );
}