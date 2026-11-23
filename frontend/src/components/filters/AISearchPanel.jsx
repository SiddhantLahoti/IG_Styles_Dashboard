import React, { useState, useRef, useEffect, useCallback } from 'react';

export default function AISearchPanel({
  isOpen,
  onClose,
  onRunAiSearch,
  onClearAiSearch,
  activeAiState,
  isSearching,
  aiStatus,
}) {
  const [textQuery, setTextQuery] = useState('');
  const [previewUrl, setPreviewUrl] = useState(null);
  const [cropBox, setCropBox] = useState({ x: 0.05, y: 0.05, w: 0.9, h: 0.9 }); // normalized 0..1
  const [dragState, setDragState] = useState(null);

  const imgRef = useRef(null);
  const fileInputRef = useRef(null);

  // Load selected or pasted image file
  const handleImageFile = useCallback((file) => {
    if (!file || !file.type.startsWith('image/')) return;
    const url = URL.createObjectURL(file);
    setPreviewUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return url;
    });
    setCropBox({ x: 0.05, y: 0.05, w: 0.9, h: 0.9 });
  }, []);

  // Support Ctrl+V image paste anywhere when panel is open
  useEffect(() => {
    if (!isOpen) return;
    const onPaste = (e) => {
      const items = e.clipboardData?.items || [];
      for (const item of items) {
        if (item.type.startsWith('image/')) {
          const file = item.getAsFile();
          if (file) {
            e.preventDefault();
            handleImageFile(file);
            break;
          }
        }
      }
    };
    window.addEventListener('paste', onPaste);
    return () => window.removeEventListener('paste', onPaste);
  }, [isOpen, handleImageFile]);

  // Interactive crop box drag & corner resize
  useEffect(() => {
    if (!dragState) return;

    const handleMouseMove = (e) => {
      if (!imgRef.current) return;
      const rect = imgRef.current.getBoundingClientRect();
      if (!rect.width || !rect.height) return;

      const dx = (e.clientX - dragState.startX) / rect.width;
      const dy = (e.clientY - dragState.startY) / rect.height;
      const { orig } = dragState;
      const minSize = 0.12;

      if (dragState.mode === 'move') {
        const nx = Math.min(Math.max(0, orig.x + dx), 1 - orig.w);
        const ny = Math.min(Math.max(0, orig.y + dy), 1 - orig.h);
        setCropBox({ ...orig, x: nx, y: ny });
      } else if (dragState.mode === 'se') {
        const nw = Math.min(Math.max(minSize, orig.w + dx), 1 - orig.x);
        const nh = Math.min(Math.max(minSize, orig.h + dy), 1 - orig.y);
        setCropBox({ ...orig, w: nw, h: nh });
      } else if (dragState.mode === 'nw') {
        const nx = Math.min(Math.max(0, orig.x + dx), orig.x + orig.w - minSize);
        const ny = Math.min(Math.max(0, orig.y + dy), orig.y + orig.h - minSize);
        setCropBox({
          x: nx,
          y: ny,
          w: orig.w + (orig.x - nx),
          h: orig.h + (orig.y - ny),
        });
      }
    };

    const handleMouseUp = () => setDragState(null);

    window.addEventListener('mousemove', handleMouseMove);
    window.addEventListener('mouseup', handleMouseUp);
    return () => {
      window.removeEventListener('mousemove', handleMouseMove);
      window.removeEventListener('mouseup', handleMouseUp);
    };
  }, [dragState]);

  // Crop selected region onto a crisp white background canvas before uploading
  const getCroppedBlob = () =>
    new Promise((resolve) => {
      const img = imgRef.current;
      if (!img || !img.naturalWidth) return resolve(null);

      const sx = Math.round(cropBox.x * img.naturalWidth);
      const sy = Math.round(cropBox.y * img.naturalHeight);
      const sw = Math.max(16, Math.round(cropBox.w * img.naturalWidth));
      const sh = Math.max(16, Math.round(cropBox.h * img.naturalHeight));

      const canvas = document.createElement('canvas');
      canvas.width = sw;
      canvas.height = sh;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#FFFFFF';
      ctx.fillRect(0, 0, sw, sh);
      ctx.drawImage(img, sx, sy, sw, sh, 0, 0, sw, sh);

      canvas.toBlob((blob) => resolve(blob), 'image/png', 0.95);
    });

  const handleTriggerImageSearch = async () => {
    const blob = await getCroppedBlob();
    if (!blob) return;
    const thumbUrl = URL.createObjectURL(blob);
    onRunAiSearch({
      imageBlob: blob,
      label: 'Visual Focus Search',
      thumbUrl,
    });
  };

  const handleTriggerTextSearch = (e) => {
    e.preventDefault();
    if (!textQuery.trim()) return;
    onRunAiSearch({
      textQuery: textQuery.trim(),
      label: `"${textQuery.trim()}"`,
      thumbUrl: null,
    });
  };

  const clearLocalImage = () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(null);
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  return (
    <div className="space-y-2.5">
      {/* Compact Active AI Search Banner (Stays visible even if panel is collapsed) */}
      {activeAiState && (
        <div className="bg-indigo-50 border border-indigo-200 rounded-xl px-3.5 py-2 flex flex-wrap items-center justify-between gap-2 shadow-2xs">
          <div className="flex items-center gap-2.5">
            {activeAiState.thumbUrl ? (
              <img
                src={activeAiState.thumbUrl}
                alt="AI Query"
                className="w-9 h-9 object-contain rounded border border-indigo-200 bg-white p-0.5"
              />
            ) : (
              <span className="w-8 h-8 rounded-lg bg-indigo-600 text-white flex items-center justify-center text-sm">
                ✨
              </span>
            )}
            <div>
              <span className="text-[10px] font-bold uppercase tracking-wider text-indigo-600 block">
                Active SigLIP 2 AI Search
              </span>
              <span className="text-xs font-semibold text-slate-800">
                {activeAiState.label} • Top {activeAiState.totalMatches} ranked matches
              </span>
            </div>
          </div>

          <button
            type="button"
            onClick={() => {
              clearLocalImage();
              setTextQuery('');
              onClearAiSearch();
            }}
            className="px-2.5 py-1 text-xs font-semibold text-rose-600 bg-white hover:bg-rose-50 border border-rose-200 rounded-lg transition-colors cursor-pointer"
          >
            ✕ Clear AI Search
          </button>
        </div>
      )}

      {/* Collapsible AI Search Panel */}
      {isOpen && (
        <div className="bg-white border border-indigo-200 rounded-xl p-4 shadow-md space-y-3">
          <div className="flex items-center justify-between border-b border-slate-100 pb-2">
            <div className="flex items-center gap-2">
              <span className="text-sm font-bold text-slate-800">
                ✨ AI Visual & Natural Language Search
              </span>
              {aiStatus?.is_indexing && (
                <span className="text-[10px] font-medium bg-amber-50 text-amber-800 border border-amber-200 px-2 py-0.5 rounded-full animate-pulse">
                  Indexing new images ({aiStatus.pending} left)...
                </span>
              )}
            </div>
            <button
              type="button"
              onClick={onClose}
              className="text-xs text-slate-400 hover:text-slate-700 font-semibold px-2 py-0.5 rounded cursor-pointer"
            >
              ✕ Hide
            </button>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {/* Left: Visual Image Search + Focus Crop Box */}
            <div className="bg-slate-50 border border-slate-200 rounded-lg p-3 space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-slate-700">
                  1. Search by Image (or Focus Crop)
                </span>
                {previewUrl && (
                  <button
                    type="button"
                    onClick={clearLocalImage}
                    className="text-[11px] text-rose-600 hover:underline font-medium cursor-pointer"
                  >
                    Remove Image
                  </button>
                )}
              </div>

              {!previewUrl ? (
                <div
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={(e) => {
                    e.preventDefault();
                    const file = e.dataTransfer.files?.[0];
                    if (file) handleImageFile(file);
                  }}
                  onClick={() => fileInputRef.current?.click()}
                  className="border-2 border-dashed border-slate-300 hover:border-indigo-400 bg-white rounded-lg p-5 text-center cursor-pointer transition-colors"
                >
                  <p className="text-xs font-semibold text-slate-700">
                    Click to upload, drag & drop, or press <kbd className="px-1.5 py-0.5 bg-slate-100 border rounded text-[10px]">Ctrl + V</kbd> to paste
                  </p>
                  <p className="text-[11px] text-slate-400 mt-1">
                    Works with 3D renders, mobile photos, or hand sketches
                  </p>
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept="image/*"
                    onChange={(e) => handleImageFile(e.target.files?.[0])}
                    className="hidden"
                  />
                </div>
              ) : (
                <div className="space-y-2">
                  <p className="text-[11px] text-slate-500">
                    Drag box or corners to focus on a specific prong, halo, or motif:
                  </p>
                  <div className="relative flex items-center justify-center bg-white border border-slate-200 rounded-lg p-2 overflow-hidden select-none">
                    <div className="relative inline-block">
                      <img
                        ref={imgRef}
                        src={previewUrl}
                        alt="Search Preview"
                        draggable={false}
                        className="max-h-52 max-w-full object-contain block"
                      />

                      {/* Interactive Focus Square */}
                      <div
                        onMouseDown={(e) => {
                          e.stopPropagation();
                          setDragState({
                            mode: 'move',
                            startX: e.clientX,
                            startY: e.clientY,
                            orig: cropBox,
                          });
                        }}
                        style={{
                          left: `${cropBox.x * 100}%`,
                          top: `${cropBox.y * 100}%`,
                          width: `${cropBox.w * 100}%`,
                          height: `${cropBox.h * 100}%`,
                        }}
                        className="absolute border-2 border-indigo-600 bg-indigo-500/10 shadow-[0_0_0_9999px_rgba(15,23,42,0.45)] cursor-move"
                      >
                        {/* Top-Left Resize Handle */}
                        <div
                          onMouseDown={(e) => {
                            e.stopPropagation();
                            setDragState({
                              mode: 'nw',
                              startX: e.clientX,
                              startY: e.clientY,
                              orig: cropBox,
                            });
                          }}
                          className="absolute -top-1.5 -left-1.5 w-3.5 h-3.5 bg-white border-2 border-indigo-600 rounded-xs cursor-nwse-resize"
                        />
                        {/* Bottom-Right Resize Handle */}
                        <div
                          onMouseDown={(e) => {
                            e.stopPropagation();
                            setDragState({
                              mode: 'se',
                              startX: e.clientX,
                              startY: e.clientY,
                              orig: cropBox,
                            });
                          }}
                          className="absolute -bottom-1.5 -right-1.5 w-3.5 h-3.5 bg-white border-2 border-indigo-600 rounded-xs cursor-nwse-resize"
                        />
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center justify-between gap-2">
                    <button
                      type="button"
                      onClick={() => setCropBox({ x: 0.02, y: 0.02, w: 0.96, h: 0.96 })}
                      className="text-[11px] text-slate-600 hover:text-slate-900 underline cursor-pointer"
                    >
                      Select Full Image
                    </button>

                    <button
                      type="button"
                      disabled={isSearching}
                      onClick={handleTriggerImageSearch}
                      className="px-3.5 py-1.5 bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold rounded-lg shadow-xs disabled:opacity-50 cursor-pointer"
                    >
                      {isSearching ? 'Searching...' : '🔍 Find Similar Styles'}
                    </button>
                  </div>
                </div>
              )}
            </div>

            {/* Right: Natural Language Description Search */}
            <form
              onSubmit={handleTriggerTextSearch}
              className="bg-slate-50 border border-slate-200 rounded-lg p-3 flex flex-col justify-between space-y-2.5"
            >
              <div className="space-y-1.5">
                <label className="block text-xs font-bold text-slate-700">
                  2. Search by Natural Language Description
                </label>
                <p className="text-[11px] text-slate-500">
                  Describe the design style, setting, or motif in plain English:
                </p>
                <textarea
                  rows={3}
                  value={textQuery}
                  onChange={(e) => setTextQuery(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      handleTriggerTextSearch(e);
                    }
                  }}
                  placeholder='e.g. "floral cluster halo ring with pear center" or "twisted rope hoop earring"'
                  className="w-full text-xs bg-white border border-slate-300 rounded-lg p-2 focus:outline-none focus:ring-2 focus:ring-indigo-500 resize-none"
                />
              </div>

              <div className="flex items-center justify-between pt-1">
                <span className="text-[10px] text-slate-400">
                  Combine with sidebar filters (Metal, Weight, Sieve) anytime
                </span>
                <button
                  type="submit"
                  disabled={isSearching || !textQuery.trim()}
                  className="px-3.5 py-1.5 bg-slate-800 hover:bg-slate-900 text-white text-xs font-bold rounded-lg shadow-xs disabled:opacity-50 cursor-pointer"
                >
                  {isSearching ? 'Searching...' : '✨ Search by Text'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}