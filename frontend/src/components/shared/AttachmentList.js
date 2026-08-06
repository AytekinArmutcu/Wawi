import React from 'react';
import { Paperclip, Download, FileText, Image, File } from 'lucide-react';

const formatFileSize = (bytes) => {
  if (!bytes) return '';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1048576).toFixed(1)} MB`;
};

const getFileIcon = (fileType) => {
  if (!fileType) return File;
  if (fileType.startsWith('image/')) return Image;
  if (fileType.includes('pdf')) return FileText;
  return File;
};

const downloadAttachment = (att) => {
  const link = document.createElement('a');
  link.href = `data:${att.file_type || 'application/octet-stream'};base64,${att.file_data}`;
  link.download = att.filename || 'Anhang';
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
};

const AttachmentList = ({ attachments, compact = false }) => {
  if (!attachments || attachments.length === 0) return null;

  if (compact) {
    return (
      <div className="flex items-center gap-2 flex-wrap">
        <Paperclip className="h-3.5 w-3.5 text-gray-400 shrink-0" />
        {attachments.map((att, i) => (
          <button
            key={att.id || i}
            onClick={(e) => { e.stopPropagation(); downloadAttachment(att); }}
            className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium bg-blue-50 text-blue-700 border border-blue-200 hover:bg-blue-100 transition-colors cursor-pointer"
            title={`${att.filename} (${formatFileSize(att.file_size)})`}
            data-testid={`attachment-download-${i}`}
          >
            <Download className="h-3 w-3" />
            {att.filename}
          </button>
        ))}
      </div>
    );
  }

  return (
    <div className="mt-2 pt-2 border-t" data-testid="attachment-section">
      <div className="flex items-center gap-2 mb-2">
        <Paperclip className="h-4 w-4 text-gray-500" />
        <span className="text-sm font-medium text-gray-700">
          Anhänge ({attachments.length})
        </span>
      </div>
      <div className="flex flex-wrap gap-2">
        {attachments.map((att, i) => {
          const IconComp = getFileIcon(att.file_type);
          return (
            <button
              key={att.id || i}
              onClick={(e) => { e.stopPropagation(); downloadAttachment(att); }}
              className="flex items-center gap-2 px-3 py-1.5 rounded-lg text-sm bg-gray-50 border border-gray-200 hover:bg-blue-50 hover:border-blue-300 transition-colors cursor-pointer group"
              title={`${att.filename} herunterladen`}
              data-testid={`attachment-download-${i}`}
            >
              <IconComp className="h-4 w-4 text-gray-400 group-hover:text-blue-500" />
              <span className="font-medium text-gray-700 group-hover:text-blue-700">{att.filename}</span>
              {att.file_size && (
                <span className="text-xs text-gray-400">{formatFileSize(att.file_size)}</span>
              )}
              <Download className="h-3.5 w-3.5 text-gray-300 group-hover:text-blue-500" />
            </button>
          );
        })}
      </div>
    </div>
  );
};

export default AttachmentList;
