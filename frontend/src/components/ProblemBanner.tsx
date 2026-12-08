import { Banner } from '@astryxdesign/core/Banner';
import type { ProblemDetails } from '../api/types';

export function ProblemBanner({
  problem,
  onDismiss,
}: {
  problem: ProblemDetails | null;
  onDismiss?: () => void;
}) {
  if (!problem) {
    return null;
  }

  return (
    <Banner
      status="error"
      container="section"
      title={`${problem.status} ${problem.title}`}
      description={problem.detail}
      isDismissable={Boolean(onDismiss)}
      onDismiss={onDismiss}
      collapsible={
        problem.errors?.length || problem.traceId || problem.errorCode
          ? { defaultIsOpen: true }
          : false
      }
    >
      <div className="mnp-form-stack">
        {problem.errorCode && (
          <div className="mnp-label mnp-num">Error code {problem.errorCode}</div>
        )}
        {problem.traceId && (
          <div className="mnp-label mnp-num">Trace ID {problem.traceId}</div>
        )}
        {problem.errors && problem.errors.length > 0 && (
          <ul className="mnp-label">
            {problem.errors.map((err, idx) => (
              <li key={`${err.field}-${idx}`}>
                {err.field}: {err.message}
              </li>
            ))}
          </ul>
        )}
      </div>
    </Banner>
  );
}
