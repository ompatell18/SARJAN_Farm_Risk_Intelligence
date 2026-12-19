import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import type { AgriculturalIntelligence as AI, BenchmarkRow, BenchmarkFinding, RedFlag } from '../../../lib/engine';
import { readEngineResult } from '../../../lib/engine';
import { BenchmarkComparison, BenchmarkFindings, EvidenceQualityPanel, RedFlagsPanel } from '../AgriculturalIntelligence';

const BENCH: BenchmarkRow = {
  indicatorId: 'ndvi_peak', label: 'Peak NDVI', section: 'seasonal_ndvi', valueKey: 'ndvi_max_5s',
  unit: '0-1 index', op: 'at_least', higherIs: 'better',
  observedValue: 0.40, expectedRange: { low: 0.68, high: null },
  status: 'BELOW', severity: 'high', deviation: 0.28, deviationPct: 41.2,
  reason: 'Below minimum', source: { id: 'KSHETRAPAL_SYNTHETIC_GENERATOR_V3', description: 'syn',
    isIllustrative: true, referencePeriod: 'Phase 2' },
  cropContext: 'RICE', districtCode: 'LDH', note: '',
};
const FINDING: BenchmarkFinding = { indicatorId: 'ndvi_peak', label: 'Peak NDVI', finding: 'NO',
  severity: 'high', reason: 'Below minimum', benchmarkSourceId: 'KSHETRAPAL_SYNTHETIC_GENERATOR_V3',
  isIllustrativeBenchmark: true };
const RED: RedFlag = { indicatorId: 'ndvi_peak', label: 'Peak NDVI', severity: 'high', status: 'BELOW',
  observedValue: 0.4, expected: '≥ 0.68', deviation: 0.28, deviationPct: 41.2, reason: 'Below minimum',
  sourceId: 'KSHETRAPAL_SYNTHETIC_GENERATOR_V3', isIllustrativeBenchmark: true,
  recommendedFollowUp: 'Field inspection recommended' };

const BLOCK: AI = {
  registryVersion: '2026.12.18-synthetic', comparisonCrop: 'RICE', districtCode: 'LDH',
  summary: { total: 1, meets: 0, above: 0, below: 1, requiresAttention: 0, insufficient: 0,
    criticalOrHighRedFlags: 1 },
  benchmarks: [BENCH], findings: [FINDING, { ...FINDING, indicatorId: 'ok', label: 'OK', finding: 'YES',
    severity: 'informational', reason: 'Fine', benchmarkSourceId: 'KSHETRAPAL_CONFIG' },
    { ...FINDING, indicatorId: 'g', label: 'Gap', finding: 'INSUFFICIENT_EVIDENCE', severity: 'informational',
      reason: 'Missing', benchmarkSourceId: 'KSHETRAPAL_CONFIG' }],
  evidenceQuality: { score: 68, classification: 'MODERATE',
    factors: { data_completeness: 0.9, source_verification: 0.0, observation_recency: 1.0,
      coverage_sufficient_share: 1.0, missing_or_estimated_values: 1.0, available_indicator_count: 1.0 },
    factorWeights: { data_completeness: 0.25, source_verification: 0.2, observation_recency: 0.15,
      coverage_sufficient_share: 0.15, missing_or_estimated_values: 0.15, available_indicator_count: 0.1 },
    explanation: 'Synthetic source caps verification.' },
  redFlags: [RED], disclaimer: 'Benchmark findings describe agricultural evidence only.',
};

describe('readEngineResult parses the agricultural_intelligence block', () => {
  it('reads every nested structure into the view', () => {
    const view = readEngineResult({
      agricultural_intelligence: {
        registry_version: '2026.12.18-synthetic', comparison_crop: 'RICE', district_code: 'LDH',
        summary: { total: 2, meets: 1, below: 1, above: 0, requires_attention: 0, insufficient: 0,
          critical_or_high_red_flags: 1 },
        benchmarks: [{ indicator_id: 'ndvi_peak', label: 'Peak NDVI', section: 'seasonal_ndvi',
          value_key: 'ndvi_max_5s', unit: '0-1', op: 'at_least', higher_is: 'better',
          observed_value: 0.4, expected_range: { low: 0.68, high: null },
          status: 'BELOW', severity: 'high', deviation: 0.28, deviation_pct: 41.2, reason: 'r',
          source: { id: 'KSHETRAPAL_SYNTHETIC_GENERATOR_V3', description: '', is_illustrative: true,
            reference_period: 'p' }, crop_context: 'RICE', district_code: 'LDH', note: '' }],
        findings: [{ indicator_id: 'ndvi_peak', label: 'Peak NDVI', finding: 'NO', severity: 'high',
          reason: 'r', benchmark_source_id: 'KSHETRAPAL_SYNTHETIC_GENERATOR_V3',
          is_illustrative_benchmark: true }],
        evidence_quality: { score: 72, classification: 'MODERATE', factors: { data_completeness: 0.8 },
          factor_weights: { data_completeness: 1.0 }, explanation: 'ok' },
        red_flags: [{ indicator_id: 'ndvi_peak', label: 'Peak NDVI', severity: 'high', status: 'BELOW',
          observed_value: 0.4, expected: '≥ 0.68', deviation: 0.28, deviation_pct: 41.2, reason: 'r',
          source_id: 'KSHETRAPAL_SYNTHETIC_GENERATOR_V3', is_illustrative_benchmark: true,
          recommended_follow_up: 'inspect' }],
        disclaimer: 'Benchmark findings describe agricultural evidence only.',
      },
      benchmark_registry_version: '2026.12.18-synthetic',
    });
    const ai = view.agriculturalIntelligence!;
    expect(ai.registryVersion).toBe('2026.12.18-synthetic');
    expect(ai.benchmarks[0]?.expectedRange).toEqual({ low: 0.68, high: null });
    expect(ai.findings[0]?.finding).toBe('NO');
    expect(ai.evidenceQuality?.classification).toBe('MODERATE');
    expect(ai.redFlags[0]?.recommendedFollowUp).toBe('inspect');
  });

  it('returns null when the backend omits the block', () => {
    const view = readEngineResult({});
    expect(view.agriculturalIntelligence).toBeNull();
  });
});

describe('<BenchmarkComparison />', () => {
  it('shows the comparison crop, the row, the expected range and the illustrative chip', () => {
    render(<BenchmarkComparison ai={BLOCK} />);
    expect(screen.getByText(/RICE/)).toBeInTheDocument();
    expect(screen.getByText('LDH')).toBeInTheDocument();
    expect(screen.getByText('Peak NDVI')).toBeInTheDocument();
    expect(screen.getByText('≥ 0.68 0-1 index')).toBeInTheDocument();
    expect(screen.getByText('Below benchmark')).toBeInTheDocument();
    expect(screen.getAllByText(/Illustrative benchmark/i).length).toBeGreaterThan(0);
  });

  it('renders the unavailable notice when the block is missing', () => {
    render(<BenchmarkComparison ai={null} />);
    expect(screen.getByText(/not available/i)).toBeInTheDocument();
  });
});

describe('<BenchmarkFindings />', () => {
  it('shows YES, NO and INSUFFICIENT EVIDENCE with reasons and the disclaimer', () => {
    render(<BenchmarkFindings ai={BLOCK} />);
    expect(screen.getByText(/YES.*meets the defined benchmark/i)).toBeInTheDocument();
    expect(screen.getByText(/NO.*does not meet the benchmark/i)).toBeInTheDocument();
    expect(screen.getByText('INSUFFICIENT EVIDENCE')).toBeInTheDocument();
    expect(screen.getByText(BLOCK.disclaimer)).toBeInTheDocument();
  });
});

describe('<EvidenceQualityPanel />', () => {
  it('shows score, classification and factor weights', () => {
    render(<EvidenceQualityPanel ai={BLOCK} />);
    expect(screen.getByText('68')).toBeInTheDocument();
    expect(screen.getByText(/Moderate evidence quality/i)).toBeInTheDocument();
    expect(screen.getByText(/Synthetic source caps/)).toBeInTheDocument();
    expect(screen.getByText('Source verification (real vs synthetic/user-supplied)')).toBeInTheDocument();
    // weights are displayed as percentages
    expect(screen.getByText('25%')).toBeInTheDocument();
  });
});

describe('<RedFlagsPanel />', () => {
  it('lists a red flag with its recommended follow-up and marks illustrative benchmark', () => {
    render(<RedFlagsPanel ai={BLOCK} />);
    expect(screen.getByText('Peak NDVI')).toBeInTheDocument();
    expect(screen.getByText(/Follow up/)).toBeInTheDocument();
    expect(screen.getByText(/Field inspection recommended/)).toBeInTheDocument();
    expect(screen.getAllByText(/Illustrative benchmark/i).length).toBeGreaterThan(0);
  });

  it('shows the no-flags message when the list is empty', () => {
    render(<RedFlagsPanel ai={{ ...BLOCK, redFlags: [] }} />);
    const text = screen.getByText(/No benchmark produced a moderate, high or critical deviation/i);
    expect(text).toBeInTheDocument();
    // evidence gaps clarifier is in the same message
    expect(within(text).getByText(/Evidence quality/i)).toBeInTheDocument();
  });
});
