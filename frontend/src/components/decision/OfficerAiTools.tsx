/**
 * Two AI helpers for the DecisionPage, both human-in-the-loop:
 *
 *  - DraftCommentButton: produces a draft comment for the chosen decision. The officer must click
 *    "Use this draft" (or edit first) to adopt it; nothing is written automatically.
 *  - OverrideCoachButton: appears only when the current decision is an override. Produces an
 *    audit-ready override justification plus a list of documentation to attach.
 *
 * Both components hide themselves when narrative health reports {enabled:false}.
 */
import { ClipboardPaste, LifeBuoy, Sparkles } from 'lucide-react';
import { useDraftComment, useNarrativeHealth, useOverrideCoach } from '../../api/queries';
import type { AssessmentResponse, DecisionType } from '../../api/types';
import { ApiError, friendlyMessage } from '../../api/errors';
import { Button } from '../ui/Button';
import { Alert, Spinner } from '../ui/Feedback';

interface DraftProps {
  assessment: AssessmentResponse;
  decision: DecisionType | '';
  officerNote: string;
  onAdopt: (text: string) => void;
}

export function DraftCommentButton({ assessment, decision, officerNote, onAdopt }: DraftProps) {
  const health = useNarrativeHealth();
  const draft = useDraftComment();
  if (health.isPending || !health.data?.enabled) return null;
  const err = draft.error instanceof ApiError ? draft.error : null;
  const disabled = !decision || draft.isPending;

  return (
    <div className="space-y-2" data-testid="draft-comment">
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs text-ink-muted">
          Optional AI draft of your comment, grounded in this assessment. You can edit it before recording.
        </p>
        <Button
          size="sm"
          variant="secondary"
          icon={<Sparkles className="size-4" />}
          disabled={disabled}
          loading={draft.isPending}
          onClick={() =>
            draft.mutate({
              assessment: assessment as unknown as Record<string, unknown>,
              decision: decision as string,
              officerNote: officerNote?.trim() || null,
            })
          }
        >
          {draft.data ? 'Regenerate draft' : 'Suggest comment'}
        </Button>
      </div>
      {!decision && <p className="text-[11px] text-ink-muted">Choose a decision above first.</p>}
      {draft.isPending && <Spinner label="Drafting…" />}
      {err && (
        <Alert tone={err.status === 503 ? 'warning' : 'error'} title="Could not draft the comment">
          {friendlyMessage(err)}
        </Alert>
      )}
      {draft.data && (
        <div className="space-y-2 rounded-lg border border-brand-500/40 bg-brand-50/30 p-3">
          <p data-testid="draft-comment-text" className="whitespace-pre-wrap text-sm leading-relaxed text-ink">
            {draft.data.text}
          </p>
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] text-ink-muted">
              AI-drafted · {draft.data.meta.model} · review and edit before recording.
            </span>
            <Button
              size="sm"
              icon={<ClipboardPaste className="size-4" />}
              onClick={() => onAdopt(draft.data!.text)}
            >
              Use this draft
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

interface CoachProps {
  assessment: AssessmentResponse;
  decision: DecisionType | '';
  officerReason: string;
  onAdopt: (text: string) => void;
}

export function OverrideCoachButton({ assessment, decision, officerReason, onAdopt }: CoachProps) {
  const health = useNarrativeHealth();
  const coach = useOverrideCoach();
  if (health.isPending || !health.data?.enabled) return null;
  const err = coach.error instanceof ApiError ? coach.error : null;
  const disabled = !decision || coach.isPending;

  return (
    <div className="space-y-2" data-testid="override-coach">
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs text-ink-muted">
          Override justification coach: names the factors you are overriding and lists documentation to attach.
        </p>
        <Button
          size="sm"
          variant="secondary"
          icon={<LifeBuoy className="size-4" />}
          disabled={disabled}
          loading={coach.isPending}
          onClick={() =>
            coach.mutate({
              assessment: assessment as unknown as Record<string, unknown>,
              decision: decision as string,
              officerReason: officerReason?.trim() || null,
            })
          }
        >
          {coach.data ? 'Regenerate coach' : 'Coach my override'}
        </Button>
      </div>
      {coach.isPending && <Spinner label="Coaching…" />}
      {err && (
        <Alert tone={err.status === 503 ? 'warning' : 'error'} title="Could not generate the coach text">
          {friendlyMessage(err)}
        </Alert>
      )}
      {coach.data && (
        <div className="space-y-2 rounded-lg border border-risk-medium/40 bg-risk-medium-bg/30 p-3">
          <p data-testid="override-coach-text" className="whitespace-pre-wrap text-sm leading-relaxed text-ink">
            {coach.data.text}
          </p>
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] text-ink-muted">
              AI-drafted · {coach.data.meta.model} · review and edit before recording.
            </span>
            <Button
              size="sm"
              icon={<ClipboardPaste className="size-4" />}
              onClick={() => onAdopt(coach.data!.text)}
            >
              Use this draft
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
