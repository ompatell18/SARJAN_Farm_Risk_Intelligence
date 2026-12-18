import type { ModelInfo } from '../../api/types';
import { formatDateTime, formatNumber, humanize } from '../../lib/format';
import { Alert } from '../ui/Feedback';
import { KeyValue } from '../ui/PageHeader';
import { Table, Td, Th } from '../ui/Table';

const METRIC_KEYS = ['n', 'prevalence', 'roc_auc', 'pr_auc', 'accuracy', 'precision', 'recall', 'f1', 'brier_score', 'expected_calibration_error'] as const;
const METRIC_LABEL: Record<string, string> = {
  n: 'Parcels', prevalence: 'High-risk share', roc_auc: 'ROC AUC', pr_auc: 'PR AUC', accuracy: 'Accuracy', precision: 'Precision',
  recall: 'Recall', f1: 'F1', brier_score: 'Brier score', expected_calibration_error: 'Calibration error (ECE)',
};

/** Model metadata and evaluation metrics exactly as published by the engine (GET /api/v1/model-info). */
export function ModelInfoPanel({ info, compact = false }: { info: ModelInfo; compact?: boolean }) {
  const metrics = Object.entries(info.evaluation_metrics ?? {}).filter(([, v]) => v && typeof v === 'object');
  return (
    <div className="space-y-5">
      {info.synthetic_data_warning && <Alert tone="warning" title="Trained on synthetic data">{info.synthetic_data_warning}</Alert>}
      <KeyValue columns={compact ? 2 : 3} items={[
        ['Model', info.model_name ?? '—'],
        ['Version', <code key="v" className="font-mono text-xs">{info.model_version}</code>],
        ['Algorithm', info.algorithm ?? info.model_type ?? '—'],
        ['Trained', formatDateTime(info.trained_at_utc)],
        ['Features', formatNumber(info.feature_count)],
        ['Classification threshold', formatNumber(info.classification_threshold)],
        ['Prediction point', info.prediction_point ?? '—'],
        ['Target', info.target_definition ?? '—'],
      ]} />
      {info.risk_bands && (
        <div>
          <h3 className="mb-2 text-sm font-semibold text-ink">Risk bands</h3>
          <ul className="space-y-1 text-sm text-ink-soft">
            {Object.entries(info.risk_bands).map(([k, v]) => <li key={k}><span className="font-medium text-ink">{humanize(k)}:</span> {String(v)}</li>)}
          </ul>
        </div>
      )}
      {!compact && metrics.length > 0 && (
        <div>
          <h3 className="mb-2 text-sm font-semibold text-ink">Evaluation metrics (as reported by the engine)</h3>
          <Table caption="Evaluation metrics per data split">
            <thead><tr><Th>Split</Th>{METRIC_KEYS.map((k) => <Th key={k} className="text-right">{METRIC_LABEL[k]}</Th>)}</tr></thead>
            <tbody>
              {metrics.map(([split, m]) => (
                <tr key={split}>
                  <Td className="font-medium text-ink">{humanize(split)}</Td>
                  {METRIC_KEYS.map((k) => <Td key={k} className="text-right tabular-nums">{formatNumber((m as Record<string, unknown>)[k])}</Td>)}
                </tr>
              ))}
            </tbody>
          </Table>
          <p className="mt-2 text-xs text-ink-muted">Metrics measure performance on synthetic data only and say nothing about performance on real borrowers.</p>
        </div>
      )}
      {info.decision_support_notice && <Alert tone="info" title="Decision support">{info.decision_support_notice}</Alert>}
    </div>
  );
}
