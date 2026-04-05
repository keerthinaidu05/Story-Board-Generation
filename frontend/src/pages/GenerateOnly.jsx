import React, { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import api from '../services/api';
import { useAuth } from '../contexts/AuthContext';

const styles = [
  { id: 'cinematic', label: 'Cinematic' },
  { id: 'anime', label: 'Anime' },
  { id: 'realistic', label: 'Realistic' },
  { id: 'fantasy', label: 'Fantasy' },
  { id: 'cyberpunk', label: 'Cyberpunk' },
];

const GenerateOnly = () => {
  const { logout } = useAuth();
  const navigate = useNavigate();

  const [story, setStory] = useState('');
  const [characterDescription, setCharacterDescription] = useState('');
  const [style, setStyle] = useState('cinematic');
  const [sceneCount, setSceneCount] = useState(4);
  const [orientation, setOrientation] = useState('landscape');

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const [images, setImages] = useState([]);

  const toDisplayImageSrc = (rawUrl) => {
    const src = typeof rawUrl === 'string' ? rawUrl.trim() : '';
    if (!src) return '';
    if (src.startsWith('data:')) return src;
    if (src.includes('image.pollinations.ai')) return src;
    if (src.startsWith('http://') || src.startsWith('https://')) {
      const base = String(api.defaults.baseURL || '').replace(/\/+$/, '');
      return `${base}/image-proxy?url=${encodeURIComponent(src)}`;
    }
    return src;
  };

  const canGenerate = useMemo(() => {
    return story.trim().length > 0 && characterDescription.trim().length > 0 && !loading;
  }, [story, characterDescription, loading]);
  const placeholderScenes = useMemo(
    () => Array.from({ length: Math.max(1, Math.min(10, Number(sceneCount) || 1)) }, (_, i) => i + 1),
    [sceneCount]
  );

  const handleGenerate = async () => {
    setError('');
    setImages([]);

    const s = story.trim();
    const c = characterDescription.trim();
    if (!s) {
      setError('Story is required.');
      return;
    }
    if (!c) {
      setError('Character description is required.');
      return;
    }

    setLoading(true);
    try {
      const body = {
        story: s,
        character_description: c,
        style: `${style}, ${orientation} composition`,
        number_of_scenes: sceneCount,
        include_prompts: false,
        orientation,
      };

      const res = await api.post('generate-scene-images', body, { timeout: 600000 });
      const list = res?.data?.images;
      if (!Array.isArray(list) || list.length === 0) {
        setError('Server did not return scene images.');
        return;
      }

      const normalized = list.map((item) => ({
        ...item,
        image_url: toDisplayImageSrc(item?.image_url),
      }));
      setImages(normalized);
      const item = {
        id: `${Date.now()}_${Math.random().toString(16).slice(2)}`,
        createdAt: new Date().toISOString(),
        story: s,
        characterDescription: c,
        style,
        orientation,
        sceneCount,
        images: normalized,
      };
      const key = 'storyboard_history_v1';
      const prev = (() => {
        try {
          const raw = localStorage.getItem(key);
          const parsed = raw ? JSON.parse(raw) : [];
          return Array.isArray(parsed) ? parsed : [];
        } catch {
          return [];
        }
      })();
      localStorage.setItem(key, JSON.stringify([item, ...prev].slice(0, 100)));
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Image generation failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col pb-12">
      <header className="sticky top-0 z-40 border-b border-slate-800/80 bg-slate-950/75 backdrop-blur-xl">
        <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-500/30 to-violet-600/20 ring-1 ring-indigo-400/30">
              <svg className="h-8 w-8 text-indigo-400" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path
                  d="M4 6h16v12H4V6zm2 2v8h12V8H6zm2 2h2v4H8v-4zm6 0h2v4h-2v-4z"
                  fill="currentColor"
                />
              </svg>
            </div>
            <div>
              <h1 className="font-display text-xl font-semibold tracking-tight text-white sm:text-2xl">
                Storyboard Studio
              </h1>
              <p className="mt-0.5 max-w-xl text-sm text-slate-400">
                Enter story + one character description. The app splits story into scenes and keeps the same character across all images.
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Link to="/home" className="rounded-xl border border-indigo-400/70 bg-indigo-500/20 px-4 py-2 text-sm font-medium text-indigo-100">
              Home
            </Link>
            <Link to="/history" className="rounded-xl border border-slate-600 bg-slate-900/80 px-4 py-2 text-sm font-medium text-slate-200">
              History
            </Link>
            <button
              type="button"
              onClick={() => {
                logout();
                navigate('/login', { replace: true });
              }}
              className="rounded-xl border border-slate-600 bg-slate-900/80 px-4 py-2 text-sm font-medium text-slate-200 transition hover:border-slate-500 hover:bg-slate-800"
            >
              Log out
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-3xl flex-1 px-4 pt-8">
        <div className="space-y-6">
          <section className="app-card p-5 sm:p-6">
            <h2 className="font-display text-lg font-semibold text-white">Story</h2>
            <p className="mt-1 text-sm text-slate-400">What happens (the model uses this for context).</p>
            <textarea
              className="app-input min-h-[140px] mt-4 resize-y font-[inherit] leading-relaxed"
              placeholder="e.g. Mara opens the door at midnight."
              value={story}
              onChange={(e) => setStory(e.target.value)}
              spellCheck
            />
          </section>

          <section className="app-card p-5 sm:p-6">
            <h2 className="font-display text-lg font-semibold text-white">Character description</h2>
            <p className="mt-1 text-sm text-slate-400">Hair, age, clothing, expression, and any unique details.</p>
            <textarea
              className="app-input mt-4 min-h-[120px] resize-y font-mono text-[13px] leading-relaxed"
              placeholder="e.g. Woman in her 30s with auburn hair, green eyes, green jacket, determined expression."
              value={characterDescription}
              onChange={(e) => setCharacterDescription(e.target.value)}
            />
          </section>

          <section className="app-card p-5 sm:p-6">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="font-display text-lg font-semibold text-white">Style</h2>
                <p className="mt-1 text-sm text-slate-400">The look for generated scene images.</p>
              </div>
            </div>

            <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-3">
              {styles.map((s) => (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => setStyle(s.id)}
                  className={`rounded-xl border px-3 py-3 text-left text-sm transition ${
                    style === s.id ? 'style-pill-active' : 'style-pill-idle'
                  }`}
                >
                  <span className="font-medium text-white">{s.label}</span>
                </button>
              ))}
            </div>
            <div className="mt-5">
              <label className="block text-sm font-medium text-slate-300">Number of scenes (1-10)</label>
              <input
                type="number"
                min={1}
                max={10}
                value={sceneCount}
                onChange={(e) => {
                  const n = parseInt(e.target.value, 10);
                  if (Number.isNaN(n)) return;
                  setSceneCount(Math.min(10, Math.max(1, n)));
                }}
                className="app-input mt-2"
              />
            </div>
            <div className="mt-5">
              <label className="block text-sm font-medium text-slate-300">Orientation</label>
              <select value={orientation} onChange={(e) => setOrientation(e.target.value)} className="app-input mt-2">
                <option value="landscape">Landscape</option>
                <option value="portrait">Portrait</option>
              </select>
            </div>
          </section>

          {error && (
            <div className="rounded-2xl border border-red-500/40 bg-red-950/50 px-4 py-3 text-sm text-red-200" role="alert">
              {error}
            </div>
          )}

          <button
            type="button"
            onClick={handleGenerate}
            disabled={!canGenerate}
            className="flex w-full items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-indigo-600 to-violet-600 py-4 text-base font-semibold text-white shadow-lg shadow-indigo-900/40 transition hover:from-indigo-500 hover:to-violet-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading ? 'Generating scenes...' : 'Generate scene images'}
          </button>

          {loading && (
            <div className="space-y-4">
              <div className="app-card flex flex-col items-center gap-4 px-8 py-8">
                <div className="relative h-12 w-12">
                  <div className="absolute inset-0 rounded-full border-4 border-indigo-500/30" />
                  <div className="absolute inset-0 animate-spin rounded-full border-4 border-transparent border-t-indigo-400" />
                </div>
                <p className="text-sm text-slate-300">
                  Splitting story into scenes and generating consistent character images...
                </p>
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                {placeholderScenes.map((sn) => (
                  <article key={sn} className="app-card overflow-hidden">
                    <div className="border-b border-slate-800 bg-slate-900/50 px-4 py-3">
                      <p className="text-sm font-medium text-slate-200">Scene {sn}: generating...</p>
                    </div>
                    <div className="flex h-40 items-center justify-center bg-slate-950/80">
                      <div className="h-10 w-10 animate-spin rounded-full border-4 border-indigo-500/30 border-t-indigo-400" />
                    </div>
                  </article>
                ))}
              </div>
            </div>
          )}

          {!loading && images.length > 0 && (
            <section className="space-y-4">
              <h3 className="font-display text-lg font-semibold text-white">Generated scenes</h3>
              <div className="grid gap-4 sm:grid-cols-2">
                {images.map((item) => (
                  <article key={item.scene_number} className="app-card overflow-hidden">
                    <div className="border-b border-slate-800 bg-slate-900/50 px-4 py-3">
                      <p className="text-sm font-medium text-slate-100">
                        Scene {item.scene_number}: {item.title || `Scene ${item.scene_number}`}
                      </p>
                    </div>
                    <div className="bg-slate-950/80">
                      <img
                        src={item.image_url}
                        alt={`Scene ${item.scene_number}`}
                        className="w-full max-h-[420px] object-contain"
                        loading="lazy"
                      />
                    </div>
                  </article>
                ))}
              </div>
            </section>
          )}
        </div>
      </main>
    </div>
  );
};

export default GenerateOnly;

