import { useEffect, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { Button } from '@astryxdesign/core/Button';
import { SegmentedControl, SegmentedControlItem } from '@astryxdesign/core/SegmentedControl';
import { TextInput } from '@astryxdesign/core/TextInput';
import { ApiProblemError } from '../api/http';
import type { ProblemDetails } from '../api/types';
import { ProblemBanner } from '../components/ProblemBanner';
import { useAuth } from '../state/AuthContext';

export function AuthPage({ initialMode = 'login' }: { initialMode?: 'login' | 'register' }) {
  const { login, register } = useAuth();
  const navigate = useNavigate();

  const [mode, setMode] = useState<'login' | 'register'>(initialMode);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [problem, setProblem] = useState<ProblemDetails | null>(null);

  useEffect(() => {
    setMode(initialMode);
    setProblem(null);
  }, [initialMode]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setProblem(null);
    try {
      if (mode === 'login') {
        await login(email.trim(), password);
      } else {
        await register(email.trim(), password, displayName.trim());
      }
      navigate('/');
    } catch (err: unknown) {
      if (err instanceof ApiProblemError) {
        setProblem(err.problem);
      } else {
        setProblem({
          title: 'Authentication error',
          status: 500,
          detail: 'Unable to reach the authentication service.',
        });
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mnp-container mnp-section--page">
      <div className="mnp-auth-box mnp-form-stack">
        <div>
          <h1 className="mnp-display mnp-h2">
            {mode === 'login' ? 'Sign in' : 'Create account'}
          </h1>
          <p className="mnp-label">
            Access personalized recommendations, ratings, watch progress, and studio routes.
          </p>
        </div>

        <SegmentedControl
          label="Authentication mode"
          value={mode}
          layout="fill"
          onChange={(val) => {
            setMode(val as 'login' | 'register');
            setProblem(null);
          }}
        >
          <SegmentedControlItem value="login" label="Sign in" />
          <SegmentedControlItem value="register" label="Create account" />
        </SegmentedControl>

        <ProblemBanner problem={problem} onDismiss={() => setProblem(null)} />

        <form className="mnp-form-stack" onSubmit={(e) => void handleSubmit(e)}>
          {mode === 'register' && (
            <TextInput
              label="Display name"
              value={displayName}
              onChange={(val) => setDisplayName(val)}
              isRequired
              placeholder="Nguyễn Văn Minh"
            />
          )}

          <TextInput
            label="Email"
            type="email"
            value={email}
            onChange={(val) => setEmail(val)}
            isRequired
            autoComplete="email"
            placeholder="name@example.com"
          />

          <TextInput
            label="Password"
            type="password"
            value={password}
            onChange={(val) => setPassword(val)}
            isRequired
            autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
            placeholder="Minimum 8 characters"
          />

          <Button
            type="submit"
            label={mode === 'login' ? 'Sign in' : 'Create account'}
            variant="primary"
            isLoading={submitting}
          />
        </form>

        {mode === 'login' && (
          <div className="mnp-form-stack">
            <span className="mnp-label">Seed QA accounts</span>
            <div className="mnp-hero-actions">
              <Button
                label="Fill admin QA"
                variant="secondary"
                size="sm"
                onClick={() => {
                  setEmail('admin@mnp.local');
                  setPassword('AdminDemo123!');
                }}
              />
              <Button
                label="Fill user QA"
                variant="secondary"
                size="sm"
                onClick={() => {
                  setEmail('minh.nguyen@example.com');
                  setPassword('UserDemo123!');
                }}
              />
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
