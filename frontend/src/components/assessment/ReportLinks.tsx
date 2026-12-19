/**
 * "Generate decision report" section shown on the AssessmentDetailPage AFTER a decision is recorded.
 *
 * Opens the printable ReportPage in a new tab for each of the three audiences. For the farmer
 * audience, the officer can pick the language before opening. The LLM is called inside the report
 * page itself; this card only opens the page.
 */
import { FileText, Languages, Printer } from 'lucide-react';
import { useState } from 'react';
import {
  AUDIENCE_DESCRIPTION,
  AUDIENCE_LABEL,
  FARMER_LETTER_LANGUAGES,
  LANGUAGE_LABEL,
  REPORT_AUDIENCES,
  type FarmerLetterLanguage,
  type ReportAudience,
} from '../../api/narrative';
import { useNarrativeHealth } from '../../api/queries';
import type { AssessmentResponse } from '../../api/types';
import { ButtonLink } from '../ui/Button';
import { AshokaChakra } from '../layout/GovtEmblem';

interface Props {
  assessment: AssessmentResponse;
}

const AUDIENCE_ICON: Record<ReportAudience, React.ReactNode> = {
  officer: <FileText className="size-4" />,
  farmer: <Languages className="size-4" />,
  bank: <Printer className="size-4" />,
};

export function ReportLinks({ assessment }: Props) {
  const health = useNarrativeHealth();
  const [language, setLanguage] = useState<FarmerLetterLanguage>('en');

  // Hidden unless a decision is recorded AND narrative is enabled.
  if (!assessment.officerDecision) return null;
  if (health.isPending || !health.data?.enabled) return null;

  const reportUrl = (audience: ReportAudience) =>
    audience === 'farmer'
      ? `/assessments/${assessment.assessmentId}/report/${audience}?lang=${language}`
      : `/assessments/${assessment.assessmentId}/report/${audience}`;

  return (
    <section
      data-testid="report-links"
      aria-labelledby="report-links-heading"
      className="space-y-4 rounded-xl border border-brand-500/30 bg-brand-50/30 p-4"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 id="report-links-heading" className="flex items-center gap-2 text-sm font-semibold text-ink">
            <AshokaChakra size={20} color="#0b2b5c" />
            Generate printable decision report
          </h3>
          <p className="mt-0.5 text-xs text-ink-muted">
            Opens a print-ready A4 document with the Government of India header, officer stamp and an AI-drafted
            body. Pick an audience; the farmer version supports Hindi, Gujarati and Marathi.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <label htmlFor="report-language" className="text-xs font-medium text-ink-muted">
            Farmer language
          </label>
          <select
            id="report-language"
            className="rounded-md border border-line-strong bg-panel px-2 py-1 text-xs"
            value={language}
            onChange={(e) => setLanguage(e.target.value as FarmerLetterLanguage)}
          >
            {FARMER_LETTER_LANGUAGES.map((l) => (
              <option key={l} value={l}>{LANGUAGE_LABEL[l]}</option>
            ))}
          </select>
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        {REPORT_AUDIENCES.map((audience) => (
          <div key={audience} className="rounded-lg border border-line bg-panel p-3">
            <div className="flex items-center gap-2 text-sm font-semibold text-ink">
              {AUDIENCE_ICON[audience]}
              {AUDIENCE_LABEL[audience]}
            </div>
            <p className="mt-1 text-xs text-ink-muted">{AUDIENCE_DESCRIPTION[audience]}</p>
            <ButtonLink
              to={reportUrl(audience)}
              target="_blank"
              rel="noopener noreferrer"
              size="sm"
              variant="secondary"
              className="mt-3"
              icon={<Printer className="size-4" />}
              data-testid={`report-link-${audience}`}
            >
              Open report
            </ButtonLink>
          </div>
        ))}
      </div>
    </section>
  );
}
