import { useEffect, useState } from 'react';
import { Button } from '@astryxdesign/core/Button';
import { Skeleton } from '@astryxdesign/core/Skeleton';
import { TextInput } from '@astryxdesign/core/TextInput';
import { Check, Copy, Film, RefreshCw, Sparkles, Users } from 'lucide-react';
import { ApiProblemError, resolveMediaUrl } from '../api/http';
import { mnpApi } from '../api/mnpApi';
import type { EndingTone, MovieAiEnding, MovieAiStory, ProblemDetails } from '../api/types';
import { ProblemBanner } from './ProblemBanner';

interface MovieAiStudioProps {
  movieId: string;
  hasVideo: boolean;
}

const TONE_OPTIONS: { value: EndingTone; label: string }[] = [
  { value: 'happy', label: 'Có hậu' },
  { value: 'twist', label: 'Lật kèo' },
  { value: 'tragic', label: 'Bi kịch' },
  { value: 'open', label: 'Kết mở' },
];

export function MovieAiStudio({ movieId, hasVideo }: MovieAiStudioProps) {
  const [story, setStory] = useState<MovieAiStory | null>(null);
  const [loadingStory, setLoadingStory] = useState(true);
  const [tone, setTone] = useState<EndingTone>('twist');
  const [customPrompt, setCustomPrompt] = useState('');
  const [ending, setEnding] = useState<MovieAiEnding | null>(null);
  const [history, setHistory] = useState<MovieAiEnding[]>([]);
  const [variation, setVariation] = useState(1);
  const [copiedPrompt, setCopiedPrompt] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [problem, setProblem] = useState<ProblemDetails | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setLoadingStory(true);
    setEnding(null);
    setHistory([]);
    setVariation(1);
    setCopiedPrompt(false);
    setProblem(null);

    mnpApi
      .getMovieAiStory(movieId, controller.signal)
      .then((res) => setStory(res))
      .catch((err) => {
        if (err instanceof DOMException && err.name === 'AbortError') return;
        setProblem(
          err instanceof ApiProblemError
            ? err.problem
            : { title: 'Lỗi tải phân tích AI', status: 500, detail: 'Không thể tải tóm tắt AI.' },
        );
      })
      .finally(() => setLoadingStory(false));

    return () => controller.abort();
  }, [movieId]);

  async function handleGenerateEnding(nextVariation = 1) {
    setGenerating(true);
    setProblem(null);
    setCopiedPrompt(false);
    try {
      const res = await mnpApi.generateMovieAiEnding(movieId, {
        tone,
        customPrompt: customPrompt.trim() || undefined,
        variation: nextVariation,
      });
      setVariation(nextVariation);
      setEnding(res);
      setHistory((prev) => [res, ...prev].slice(0, 5));
    } catch (err) {
      setProblem(
        err instanceof ApiProblemError
          ? err.problem
          : { title: 'Lỗi tạo cái kết', status: 500, detail: 'Không thể tạo cái kết thay thế.' },
      );
    } finally {
      setGenerating(false);
    }
  }

  async function handleCopyFlowPrompt() {
    if (!ending?.flowPrompt || !navigator.clipboard) return;
    try {
      await navigator.clipboard.writeText(ending.flowPrompt);
      setCopiedPrompt(true);
    } catch {
      setCopiedPrompt(false);
    }
  }

  const nextVariantNum = variation >= 10 ? 1 : variation + 1;

  return (
    <section className="mnp-section" aria-label="AI Story and Alternate Ending">
      <div className="mnp-section-head">
        <div>
          <h2 className="mnp-display mnp-h2">Tóm tắt AI, cốt truyện &amp; hệ thống nhân vật</h2>
          <p className="mnp-label mnp-num">
            {story
              ? `Nguồn phân tích: ${story.provider}`
              : 'Đang phân tích cấu trúc 3 hồi và tuyến nhân vật'}
          </p>
        </div>
        {!hasVideo && (
          <p className="mnp-ai-note">
            Phim này chỉ có metadata; mở Sintel, Big Buck Bunny hoặc Tears of Steel để phát MP4 mẫu.
          </p>
        )}
      </div>

      <ProblemBanner problem={problem} onDismiss={() => setProblem(null)} />

      {loadingStory ? (
        <Skeleton height={210} />
      ) : story ? (
        <div className="mnp-ai-grid">
          <div className="mnp-well mnp-form-stack">
            <div>
              <div className="mnp-label">Tóm tắt nhanh</div>
              <p className="mnp-deck-sub">{story.summary}</p>
            </div>

            <div>
              <div className="mnp-label">Cấu trúc cốt truyện (3 hồi)</div>
              <dl className="mnp-spec-list">
                {story.plot.map((item) => (
                  <div key={item.act} className="mnp-spec-row mnp-ai-plot-row">
                    <dt className="mnp-spec-dt">{item.act}</dt>
                    <dd className="mnp-spec-dd">{item.detail}</dd>
                  </div>
                ))}
              </dl>
            </div>

            <div>
              <div className="mnp-label mnp-ai-subhead">
                <Users size={14} strokeWidth={1.5} />
                <span>Hệ thống nhân vật</span>
              </div>
              <div className="mnp-ai-char-list">
                {story.characters.map((char) => (
                  <div key={char.name} className="mnp-ai-char-card">
                    <div className="mnp-film-title">
                      {char.name} <span className="mnp-label">— {char.role}</span>
                    </div>
                    <p className="mnp-label">{char.arc}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="mnp-well mnp-form-stack">
            <div>
              <div className="mnp-label mnp-ai-subhead">
                <Sparkles size={14} strokeWidth={1.5} />
                <span>AI tạo cái kết thay thế</span>
              </div>
              <p className="mnp-label">
                Chọn sắc thái cái kết, tạo kịch bản phân cảnh 3 hồi và xuất prompt dựng video cho Google Flow.
              </p>
            </div>

            <div>
              <div className="mnp-label">Phong cách cái kết</div>
              <div className="mnp-rating-strip">
                {TONE_OPTIONS.map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    disabled={generating}
                    className={tone === opt.value ? 'mnp-score-btn is-active' : 'mnp-score-btn'}
                    onClick={() => setTone(opt.value)}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>

            <TextInput
              label="Gợi ý tình tiết cho AI (tùy chọn)"
              placeholder="Ví dụ: Nhân vật chính quay ngược thời gian..."
              value={customPrompt}
              hasClear
              onChange={(val) => setCustomPrompt(val)}
              onEnter={() => void handleGenerateEnding(1)}
            />

            <div className="mnp-ai-actions">
              <Button
                label={generating ? 'Đang sáng tác cái kết...' : 'AI tạo cái kết'}
                variant="primary"
                isDisabled={generating}
                icon={<Sparkles size={16} strokeWidth={1.5} />}
                onClick={() => void handleGenerateEnding(1)}
              />
              {ending && (
                <Button
                  label="Tạo biến thể khác"
                  variant="secondary"
                  isDisabled={generating}
                  icon={<RefreshCw size={15} strokeWidth={1.5} />}
                  onClick={() => void handleGenerateEnding(nextVariantNum)}
                />
              )}
            </div>

            {history.length > 1 && (
              <div>
                <div className="mnp-label">Lịch sử cái kết đã tạo ({history.length})</div>
                <div className="mnp-rating-strip">
                  {history.map((item, idx) => (
                    <button
                      key={`${item.generatedAt}-${idx}`}
                      type="button"
                      className={ending === item ? 'mnp-score-btn is-active' : 'mnp-score-btn'}
                      onClick={() => {
                        setEnding(item);
                        setCopiedPrompt(false);
                      }}
                    >
                      {item.toneLabel} #{item.variation}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {ending && (
              <div className="mnp-ai-result">
                <div className="mnp-label mnp-num">
                  {ending.toneLabel} · Biến thể #{ending.variation} · {ending.provider}
                </div>
                <h3 className="mnp-display mnp-h3">{ending.alternateTitle}</h3>
                {(ending.videoUrl || ending.storyboardUrl) && (
                  <div className="mnp-ai-media-frame">
                    {ending.videoUrl ? (
                      <>
                        <video
                          key={`${ending.videoUrl}-${ending.variation}`}
                          className="mnp-ai-video"
                          controls
                          playsInline
                          preload="metadata"
                          poster={ending.storyboardUrl ?? undefined}
                          src={resolveMediaUrl(ending.videoUrl)}
                        />
                        <div className="mnp-label mnp-ai-media-caption">
                          {ending.videoSource === 'flow-demo-clip'
                            ? `Clip cái kết demo (Google Flow / Veo preview) · ${ending.toneLabel}`
                            : `Clip minh họa hồi kết · ${ending.toneLabel}`}
                        </div>
                      </>
                    ) : ending.storyboardUrl ? (
                      <>
                        <img
                          className="mnp-ai-hero-img"
                          src={ending.storyboardUrl}
                          alt={ending.alternateTitle}
                          loading="lazy"
                        />
                        <div className="mnp-label mnp-ai-media-caption">
                          Khung hình storyboard cảnh kết · {ending.toneLabel}
                        </div>
                      </>
                    ) : null}
                  </div>
                )}
                <p className="mnp-deck-sub">{ending.endingText}</p>
                <p className="mnp-ai-quote">Cảnh kết: {ending.epilogueBeat}</p>

                {ending.scenes?.length > 0 && (
                  <div className="mnp-ai-scenes">
                    <div className="mnp-label mnp-ai-subhead">
                      <Film size={14} strokeWidth={1.5} />
                      <span>Kịch bản phân cảnh ({ending.scenes.length} cảnh)</span>
                    </div>
                    {ending.scenes.map((scene) => (
                      <div key={scene.sceneNumber} className="mnp-ai-scene-card">
                        {scene.imageUrl ? (
                          <div className="mnp-ai-scene-grid">
                            <img
                              className="mnp-ai-scene-thumb"
                              src={scene.imageUrl}
                              alt={scene.heading}
                              loading="lazy"
                            />
                            <div className="mnp-ai-scene-body">
                              <div className="mnp-film-title">{scene.heading}</div>
                              <p className="mnp-label mnp-num">Góc máy: {scene.camera}</p>
                              <p className="mnp-label">{scene.action}</p>
                              <p className="mnp-ai-quote">{scene.dialogue}</p>
                            </div>
                          </div>
                        ) : (
                          <>
                            <div className="mnp-film-title">{scene.heading}</div>
                            <p className="mnp-label mnp-num">Góc máy: {scene.camera}</p>
                            <p className="mnp-label">{scene.action}</p>
                            <p className="mnp-ai-quote">{scene.dialogue}</p>
                          </>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                {ending.flowPrompt && (
                  <div className="mnp-ai-flow-box">
                    <div className="mnp-ai-flow-head">
                      <span className="mnp-label">Prompt dựng video (Google Flow / Veo)</span>
                      <button
                        type="button"
                        className="mnp-score-btn"
                        onClick={() => void handleCopyFlowPrompt()}
                      >
                        <span className="mnp-ai-subhead">
                          {copiedPrompt ? <Check size={12} /> : <Copy size={12} />}
                          <span>{copiedPrompt ? 'Đã copy' : 'Copy prompt Flow'}</span>
                        </span>
                      </button>
                    </div>
                    <p className="mnp-label mnp-num">{ending.flowPrompt}</p>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      ) : null}
    </section>
  );
}
