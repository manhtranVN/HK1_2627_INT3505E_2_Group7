import { useEffect, useState } from 'react';
import { Button } from '@astryxdesign/core/Button';
import { Skeleton } from '@astryxdesign/core/Skeleton';
import { TextInput } from '@astryxdesign/core/TextInput';
import { Sparkles, Users } from 'lucide-react';
import { ApiProblemError } from '../api/http';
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
  const [generating, setGenerating] = useState(false);
  const [problem, setProblem] = useState<ProblemDetails | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setLoadingStory(true);
    setEnding(null);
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

  async function handleGenerateEnding() {
    setGenerating(true);
    setProblem(null);
    try {
      const res = await mnpApi.generateMovieAiEnding(movieId, {
        tone,
        customPrompt: customPrompt.trim() || undefined,
      });
      setEnding(res);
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
                Chọn sắc thái cái kết và thêm tình tiết tùy chọn để AI viết lại đoạn kết của phim.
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
              onEnter={() => void handleGenerateEnding()}
            />

            <div>
              <Button
                label={generating ? 'Đang sáng tác cái kết...' : 'AI tạo cái kết'}
                variant="primary"
                isDisabled={generating}
                icon={<Sparkles size={16} strokeWidth={1.5} />}
                onClick={() => void handleGenerateEnding()}
              />
            </div>

            {ending && (
              <div className="mnp-ai-result">
                <div className="mnp-label mnp-num">
                  {ending.toneLabel} · {ending.provider}
                </div>
                <h3 className="mnp-display mnp-h3">{ending.alternateTitle}</h3>
                <p className="mnp-deck-sub">{ending.endingText}</p>
                <p className="mnp-ai-quote">Cảnh kết: {ending.epilogueBeat}</p>
              </div>
            )}
          </div>
        </div>
      ) : null}
    </section>
  );
}
