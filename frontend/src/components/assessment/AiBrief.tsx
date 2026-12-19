/**
 * "AI assessment brief" card.
 *
 * Deliberately opt-in: nothing is sent to OpenAI until the officer clicks the button. Every call runs
 * via the Core API proxy (/api/v1/narrative/brief), so Keycloak auth and per-user rate limits apply.
 * When the narrative health query reports {enabled:false} - key missing, kill switch off, or the
 * provider unreachable - the whole card renders nothing, so the UI never advertises an unavailable
 * feature.
 */
import { Sparkles } from 'lucide-react';
import type { AssessmentResponse } from '../../api/types';
import { useNarrativeBrief, useNarrativeHealth } from '../../api/queries';
import { Button } from '../ui/Button';
import { Alert, Spinner } from '../ui/Feedback';
import { ApiError, friendlyMessage } from '../../api/errors';

interface Props {
  assessment: AssessmentResponse;
}

export function AiBrief({ assessment }: Props) {
  const health = useNarrativeHealth();
  const brief = useNarrativeBrief();

  if (health.isPending) return null;
  if (!health.data?.enabled) return null;

  const err = brief.error instanceof ApiError ? brief.error : null;

  return (
    <section
      aria-labelledby="ai-brief-heading"
      className="space-y-3 rounded-xl border border-brand-500/30 bg-brand-50/30 p-4"
      data-testid="ai-brief"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 id="ai-brief-heading" className="flex items-center gap-2 text-sm font-semibold text-ink">
            <Sparkles className="size-4 text-brand-700" aria-hidden />
            AI assessment brief
          </h3>
          <p className="mt-0.5 text-xs text-ink-muted">
            Plain-English paragraph grounded in this assessment. The officer owns the final decision.
          </p>
        </div>
        <Button
          size="sm"
          variant={brief.data ? 'secondary' : 'primary'}
          onClick={() => brief.mutate(assessment as unknown as Record<string, unknown>)}
          loading={brief.isPending}
          disabled={brief.isPending}
        >
          {brief.data ? 'Regenerate' : 'Generate brief'}
        </Button>
      </div>

      {brief.isPending && <Spinner label="Drafting brief…" />}

      {err && (
        <Alert tone={err.status === 503 ? 'warning' : 'error'} title="Could not generate the brief">
          {friendlyMessage(err)}
        </Alert>
      )}

      {brief.data && (
        <div className="space-y-2">
          <p
            data-testid="ai-brief-text"
            className="whitespace-pre-wrap rounded-lg border border-line bg-panel p-3 text-sm leading-relaxed text-ink"
          >
            {brief.data.text}
          </p>
          <p className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-ink-muted">
            <span>Model: {brief.data.meta.model}</span>
            <span>{brief.data.meta.cached ? 'Cached' : `${brief.data.meta.duration_ms} ms`}</span>
            <span>AI-drafted - review before relying on it.</span>
          </p>
        </div>
      )}
    </section>
  );
}
