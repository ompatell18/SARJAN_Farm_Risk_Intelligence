import { describe, expect, it } from 'vitest';
import { checkWkt } from './wkt';
import { isOverride } from './override';
import { readEngineResult, noScoreReason } from './engine';
import { navFor, canAccess } from './access';
import { validateLoanTerms, toLoanTerms, EMPTY_TERMS, formatLoanTenure } from './loanTerms';
import { validateParcel } from '../pages/ParcelRegisterPage';
import { validateDecision } from '../pages/DecisionPage';
import { completedAssessment, partialAssessment, failedAssessment } from '../test/utils';

const SQUARE = 'POLYGON((75.85 30.90, 75.853 30.90, 75.853 30.9025, 75.85 30.9025, 75.85 30.90))';

describe('WKT checks', () => {
  it('accepts a closed polygon and counts vertices', () => {
    const r = checkWkt(SQUARE);
    expect(r.ok).toBe(true);
    expect(r.type).toBe('POLYGON');
    expect(r.vertexCount).toBe(5);
  });
  it('rejects an unclosed ring without repairing it', () => {
    const r = checkWkt('POLYGON((75.85 30.90, 75.853 30.90, 75.853 30.9025, 75.85 30.9025))');
    expect(r.ok).toBe(false);
    expect(r.errors.join(' ')).toMatch(/not closed/);
  });
  it('rejects too few points, bad numbers, out-of-range values and non-WKT', () => {
    expect(checkWkt('POLYGON((1 1, 2 2, 1 1))').errors.join(' ')).toMatch(/at least 4/);
    expect(checkWkt('POLYGON((a b, 1 1, 2 2, a b))').ok).toBe(false);
    expect(checkWkt('POLYGON((200 1, 201 1, 201 2, 200 1))').errors.join(' ')).toMatch(/outside/);
    expect(checkWkt('LINESTRING(1 1, 2 2)').ok).toBe(false);
    expect(checkWkt('').ok).toBe(false);
  });
  it('warns about swapped latitude/longitude but does not change anything', () => {
    const swapped = 'POLYGON((30.90 75.85, 30.90 75.853, 30.9025 75.853, 30.90 75.85))';
    const r = checkWkt(swapped);
    expect(r.ok).toBe(true);
    expect(r.warnings[0]).toMatch(/longitude first/);
  });
  it('accepts multipolygons', () => {
    expect(checkWkt(`MULTIPOLYGON(((75.85 30.90, 75.853 30.90, 75.853 30.9025, 75.85 30.90)),((76 31, 76.1 31, 76.1 31.1, 76 31)))`).ok).toBe(true);
  });
});

describe('override rule (mirror of DecisionService.isOverride)', () => {
  it.each([
    ['COMPLETED', 'High', 'APPROVE', true], ['COMPLETED', 'Low', 'REJECT', true], ['COMPLETED', 'Medium', 'APPROVE', false],
    ['COMPLETED', 'Medium', 'REJECT', false], ['COMPLETED', 'Low', 'APPROVE', false], ['COMPLETED', 'High', 'REJECT', false],
    ['PARTIALLY_AVAILABLE', null, 'APPROVE', true], ['PARTIALLY_AVAILABLE', null, 'REJECT', true],
    ['PARTIALLY_AVAILABLE', null, 'REFER_FOR_REVIEW', false], ['COMPLETED', 'High', 'REQUEST_MORE_INFORMATION', false],
  ] as const)('%s / %s / %s → %s', (status, band, decision, expected) => {
    expect(isOverride(status, band, decision)).toBe(expected);
  });
});

describe('engine result reader', () => {
  it('splits contributors strictly by SHAP sign', () => {
    const v = readEngineResult(completedAssessment.result);
    expect(v.explainability!.increasing.length).toBeGreaterThan(0);
    expect(v.explainability!.protective.length).toBeGreaterThan(0);
    expect(v.explainability!.increasing.every((c) => c.contribution > 0)).toBe(true);
    expect(v.explainability!.protective.every((c) => c.contribution < 0)).toBe(true);
    expect(v.prediction?.score).toBe(9);
  });
  it('returns null prediction and explanation for partial results instead of zeros', () => {
    const v = readEngineResult(partialAssessment.result);
    expect(v.prediction).toBeNull();
    expect(v.explainability).toBeNull();
    expect(v.missingFeatures.length).toBe(36);
    expect(v.error?.code).toBe('INSUFFICIENT_INDICATOR_DATA');
    expect(noScoreReason('PARTIALLY_AVAILABLE', partialAssessment.errorCode, v)).toMatch(/does not guess/);
  });
  it('keeps missing indicator values as null', () => {
    const v = readEngineResult(partialAssessment.result);
    const allValues = v.indicators.flatMap((g) => Object.values(g.values));
    expect(allValues).toContain(null);
  });
  it('explains failed results and tolerates garbage input', () => {
    const v = readEngineResult(failedAssessment.result);
    expect(noScoreReason('FAILED', 'INVALID_GEOMETRY', v)).toMatch(/^The assessment failed/);
    const empty = readEngineResult('not json');
    expect(empty.prediction).toBeNull();
    expect(empty.indicators).toEqual([]);
  });
});

describe('role access map', () => {
  it('shows each role only its own navigation', () => {
    const labels = (r: Parameters<typeof navFor>[0]) => navFor(r).map((i) => i.label);
    expect(labels(['LOAN_OFFICER'])).toEqual(['Dashboard', 'Register parcel', 'Assessment history', 'Record decisions']);
    expect(labels(['CREDIT_MANAGER'])).toEqual(['Dashboard', 'Assessment history', 'Decision review', 'Model information']);
    expect(labels(['RISK_ANALYST'])).toEqual(['Dashboard', 'Assessment history', 'Indicators & explanations', 'Model information']);
    expect(labels(['ADMIN'])).toEqual(['Dashboard', 'Parcel management', 'Assessment history', 'Model information', 'Audit events']);
    expect(labels([])).toEqual([]);
  });
  it('mirrors the backend matrix', () => {
    expect(canAccess(['LOAN_OFFICER'], 'modelInfo')).toBe(false);
    expect(canAccess(['RISK_ANALYST'], 'createAssessment')).toBe(false);
    expect(canAccess(['CREDIT_MANAGER'], 'recordDecision')).toBe(false);
    expect(canAccess(['ADMIN'], 'audit')).toBe(true);
    expect(canAccess(undefined, 'dashboard')).toBe(false);
  });
});

describe('form validation', () => {
  it('validates loan terms like the API', () => {
    expect(validateLoanTerms(EMPTY_TERMS).loanAmountInr).toBeDefined();
    expect(validateLoanTerms({ ...EMPTY_TERMS, loanAmountInr: '100000' }).loanToSofRatio).toMatch(/or both/);
    expect(validateLoanTerms({ ...EMPTY_TERMS, loanAmountInr: '100000', loanToSofRatio: '6' }).loanToSofRatio).toBeDefined();
    expect(validateLoanTerms({ ...EMPTY_TERMS, loanAmountInr: '100000', loanToSofRatio: '0.8', financedSeason: 'SUMMER' }).financedSeason).toBeDefined();
    const ok = { ...EMPTY_TERMS, loanAmountInr: '150000', scaleOfFinanceInrHa: '60000', loanTenureMonths: '18' };
    expect(validateLoanTerms(ok)).toEqual({});
    expect(toLoanTerms(ok)).toEqual({ loanAmountInr: 150000, scaleOfFinanceInrHa: 60000, financedSeason: 'RABI_2023_24' });
    expect(validateLoanTerms({ ...ok, loanTenureMonths: '0' }).loanTenureMonths).toBeDefined();
    expect(validateLoanTerms({ ...ok, loanTenureMonths: '361' }).loanTenureMonths).toBeDefined();
    expect(validateLoanTerms({ ...ok, loanTenureMonths: '12.5' }).loanTenureMonths).toBeDefined();
    expect(formatLoanTenure('6')).toBe('6 months');
    expect(formatLoanTenure('12')).toBe('12 months (1 year)');
    expect(formatLoanTenure('18')).toBe('18 months (1 year 6 months)');
  });
  it('validates parcel registration fields', () => {
    const base = { parcelId: 'SYN-TEST-1', boundaryWkt: SQUARE, recordedAreaHa: '', stateName: '', districtName: '', villageName: '', soilType: '' as const };
    expect(validateParcel(base)).toEqual({});
    expect(validateParcel({ ...base, parcelId: 'bad id!' }).parcelId).toBeDefined();
    expect(validateParcel({ ...base, recordedAreaHa: '-2' }).recordedAreaHa).toBeDefined();
    expect(validateParcel({ ...base, villageName: 'Village<script>' }).villageName).toBeDefined();
    expect(validateParcel({ ...base, stateName: 'Puñjab (ਪੰਜਾਬ)' }).stateName).toBeUndefined();
  });
  it('requires comments and an override reason for overrides', () => {
    const low = { status: 'COMPLETED' as const, risk: completedAssessment.risk };
    expect(validateDecision({ decision: '', comments: '', overrideReason: '' }, low)).toMatchObject({ decision: expect.any(String), comments: expect.any(String) });
    expect(validateDecision({ decision: 'REJECT', comments: 'x', overrideReason: '' }, low).overrideReason).toBeDefined();
    expect(validateDecision({ decision: 'APPROVE', comments: 'x', overrideReason: '' }, low)).toEqual({});
    expect(validateDecision({ decision: 'APPROVE', comments: 'x', overrideReason: '' }, { status: 'PARTIALLY_AVAILABLE', risk: null }).overrideReason).toBeDefined();
  });
});
