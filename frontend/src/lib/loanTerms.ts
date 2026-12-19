import { FINANCED_CROPS, type FinancedCrop, type LoanTermsRequest } from '../api/types';

export interface LoanTermsForm {
  loanAmountInr: string;
  loanToSofRatio: string;
  scaleOfFinanceInrHa: string;
  loanTenureMonths: string;
  financedCrop: '' | FinancedCrop;
  financedSeason: string;
}

export const DEFAULT_SEASON = 'RABI_2023_24';
export const EMPTY_TERMS: LoanTermsForm = { loanAmountInr: '', loanToSofRatio: '', scaleOfFinanceInrHa: '', loanTenureMonths: '', financedCrop: '', financedSeason: DEFAULT_SEASON };

function decimal(v: string, intDigits: number, fracDigits: number): boolean {
  return new RegExp(`^\\d{1,${intDigits}}(\\.\\d{1,${fracDigits}})?$`).test(v);
}

/** Mirrors LoanTermsRequest validation in the Java API (which re-validates every field). */
export function validateLoanTerms(f: LoanTermsForm): Partial<Record<keyof LoanTermsForm, string>> {
  const e: Partial<Record<keyof LoanTermsForm, string>> = {};
  const amt = f.loanAmountInr.trim();
  if (!amt) e.loanAmountInr = 'Loan amount is required.';
  else if (!decimal(amt, 12, 2) || Number(amt) <= 0) e.loanAmountInr = 'Enter a positive amount in rupees (up to 2 decimals).';
  else if (Number(amt) > 1e9) e.loanAmountInr = 'At most ₹1,000,000,000.';
  const ratio = f.loanToSofRatio.trim();
  const sof = f.scaleOfFinanceInrHa.trim();
  if (!ratio && !sof) e.loanToSofRatio = 'Enter the loan-to-scale-of-finance ratio, the scale of finance, or both.';
  if (ratio && (!decimal(ratio, 1, 4) || Number(ratio) <= 0 || Number(ratio) > 5)) e.loanToSofRatio = 'A positive ratio up to 5 (up to 4 decimals).';
  if (sof && (!decimal(sof, 7, 2) || Number(sof) <= 0 || Number(sof) > 1e6)) e.scaleOfFinanceInrHa = 'A positive amount per hectare up to ₹1,000,000.';
  const tenure = f.loanTenureMonths.trim();
  if (tenure && (!/^\d+$/.test(tenure) || Number(tenure) < 1 || Number(tenure) > 360)) {
    e.loanTenureMonths = 'Enter a whole number of months between 1 and 360.';
  }
  if (f.financedCrop && !FINANCED_CROPS.includes(f.financedCrop)) e.financedCrop = 'Choose a supported crop.';
  if (!/^(KHARIF_\d{4}|RABI_\d{4}_\d{2})$/.test(f.financedSeason.trim())) e.financedSeason = 'Use KHARIF_YYYY or RABI_YYYY_YY.';
  return e;
}

export function toLoanTerms(f: LoanTermsForm): LoanTermsRequest {
  const t: LoanTermsRequest = { loanAmountInr: Number(f.loanAmountInr), financedSeason: f.financedSeason.trim() };
  if (f.loanToSofRatio.trim()) t.loanToSofRatio = Number(f.loanToSofRatio);
  if (f.scaleOfFinanceInrHa.trim()) t.scaleOfFinanceInrHa = Number(f.scaleOfFinanceInrHa);
  if (f.financedCrop) t.financedCrop = f.financedCrop;
  return t;
}

export function formatLoanTenure(monthsStr: string): string | null {
  const t = monthsStr.trim();
  if (!/^\d+$/.test(t)) return null;
  const total = Number(t);
  if (total < 1 || total > 360) return null;
  const years = Math.floor(total / 12);
  const rem = total % 12;
  const unit = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`;
  if (years === 0) return unit(total, 'month');
  const human = rem === 0 ? unit(years, 'year') : `${unit(years, 'year')} ${unit(rem, 'month')}`;
  return `${unit(total, 'month')} (${human})`;
}

export function newIdempotencyKey(): string {
  return `web-${crypto.randomUUID()}`;
}
