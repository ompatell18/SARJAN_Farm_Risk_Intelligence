/**
 * Multilingual farmer-facing letter. Mirrors AiBrief: opt-in, gated on narrative health, always labels
 * output as AI-drafted. Supports en/hi/gu/mr. Does not state a loan decision (the prompt forbids it).
 */
import { Languages } from 'lucide-react';
import { useState } from 'react';
import {
  FARMER_LETTER_LANGUAGES,
  LANGUAGE_LABEL,
  type FarmerLetterLanguage,
} from '../../api/narrative';
import { useFarmerLetter, useNarrativeHealth } from '../../api/queries';
import type { AssessmentResponse } from '../../api/types';
import { ApiError, friendlyMessage } from '../../api/errors';
import { Button } from '../ui/Button';
import { Alert, Spinner } from '../ui/Feedback';

interface Props {
  assessment: AssessmentResponse;
}

export function FarmerLetter({ assessment }: Props) {
  const health = useNarrativeHealth();
  const letter = useFarmerLetter();
  const [language, setLanguage] = useState<FarmerLetterLanguage>('en');

  if (health.isPending) return null;
  if (!health.data?.enabled) return null;

  const err = letter.error instanceof ApiError ? letter.error : null;

  return (
    <section
      aria-labelledby="farmer-letter-heading"
      className="space-y-3 rounded-xl border border-line bg-surface/50 p-4"
      data-testid="farmer-letter"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 id="farmer-letter-heading" className="flex items-center gap-2 text-sm font-semibold text-ink">
            <Languages className="size-4 text-brand-700" aria-hidden />
            Farmer-facing explanation
          </h3>
          <p className="mt-0.5 text-xs text-ink-muted">
            A short letter the farmer can read. Describes the assessment; never states a loan decision.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <label htmlFor="farmer-letter-language" className="text-xs font-medium text-ink-muted">
            Language
          </label>
          <select
            id="farmer-letter-language"
            className="rounded-md border border-line-strong bg-panel px-2 py-1 text-xs"
            value={language}
            onChange={(e) => setLanguage(e.target.value as FarmerLetterLanguage)}
          >
            {FARMER_LETTER_LANGUAGES.map((l) => (
              <option key={l} value={l}>{LANGUAGE_LABEL[l]}</option>
            ))}
          </select>
          <Button
            size="sm"
            onClick={() =>
              letter.mutate({
                assessment: assessment as unknown as Record<string, unknown>,
                language,
              })
            }
            loading={letter.isPending}
            disabled={letter.isPending}
          >
            {letter.data ? 'Regenerate' : 'Generate letter'}
          </Button>
        </div>
      </div>

      {letter.isPending && <Spinner label="Drafting letter…" />}

      {err && (
        <Alert tone={err.status === 503 ? 'warning' : 'error'} title="Could not generate the letter">
          {friendlyMessage(err)}
        </Alert>
      )}

      {letter.data && (
        <div className="space-y-2">
          <p
            data-testid="farmer-letter-text"
            className="whitespace-pre-wrap rounded-lg border border-line bg-panel p-3 text-sm leading-relaxed text-ink"
          >
            {letter.data.text}
          </p>
          <p className="text-[11px] text-ink-muted">
            AI-drafted · {letter.data.meta.model} · review before sharing with the applicant.
          </p>
        </div>
      )}
    </section>
  );
}
