import React, { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';

const HISTORY_KEY = 'storyboard_history_v1';

function readHistory() {
  try {
    const raw = localStorage.getItem(HISTORY_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function History() {
  const [items, setItems] = useState(() => readHistory());

  const hasItems = useMemo(() => items.length > 0, [items]);

  const clearAll = () => {
    const ok = window.confirm('Delete all history items?');
    if (!ok) return;
    localStorage.removeItem(HISTORY_KEY);
    setItems([]);
  };

  const removeOne = (id) => {
    const next = items.filter((x) => x.id !== id);
    localStorage.setItem(HISTORY_KEY, JSON.stringify(next));
    setItems(next);
  };

  return (
    <div className="min-h-screen pb-12">
      <header className="sticky top-0 z-40 border-b border-slate-800/80 bg-slate-950/75 backdrop-blur-xl">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-4">
          <h1 className="font-display text-xl font-semibold tracking-tight text-white sm:text-2xl">History</h1>
          <nav className="flex items-center gap-2">
            <Link to="/home" className="rounded-xl border border-slate-600 bg-slate-900/80 px-4 py-2 text-sm font-medium text-slate-200">
              Home
            </Link>
            <Link to="/history" className="rounded-xl border border-indigo-400/70 bg-indigo-500/20 px-4 py-2 text-sm font-medium text-indigo-100">
              History
            </Link>
          </nav>
        </div>
      </header>

      <main className="mx-auto w-full max-w-5xl px-4 pt-8">
        {!hasItems ? (
          <div className="app-card p-6 text-slate-300">No history yet. Generate images from Home first.</div>
        ) : (
          <>
            <div className="mb-4 flex justify-end">
              <button onClick={clearAll} type="button" className="rounded-xl border border-red-500/40 bg-red-950/40 px-3 py-2 text-sm text-red-200">
                Clear history
              </button>
            </div>
            <div className="space-y-4">
              {items.map((it) => (
                <article key={it.id} className="app-card overflow-hidden">
                  <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
                    <p className="text-sm text-slate-300">
                      {new Date(it.createdAt).toLocaleString()} · {it.style} · {it.orientation} · {it.sceneCount} scene
                      {it.sceneCount === 1 ? '' : 's'}
                    </p>
                    <button
                      type="button"
                      className="rounded-lg border border-red-500/40 bg-red-950/30 px-2.5 py-1 text-xs text-red-200"
                      onClick={() => removeOne(it.id)}
                    >
                      Delete
                    </button>
                  </div>
                  <div className="grid gap-4 p-4 sm:grid-cols-2">
                    <div>
                      <p className="mb-1 text-xs uppercase tracking-wide text-slate-500">Story</p>
                      <p className="text-sm text-slate-300">{it.story}</p>
                      <p className="mb-1 mt-3 text-xs uppercase tracking-wide text-slate-500">Character</p>
                      <p className="text-sm text-slate-300">{it.characterDescription}</p>
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      {(it.images || []).slice(0, 4).map((img, idx) => (
                        <img key={idx} src={img.image_url} alt={`Scene ${img.scene_number || idx + 1}`} className="h-28 w-full rounded-lg object-cover" />
                      ))}
                    </div>
                  </div>
                </article>
              ))}
            </div>
          </>
        )}
      </main>
    </div>
  );
}

export default History;

