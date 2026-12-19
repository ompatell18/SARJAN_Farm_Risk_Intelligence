import { useModelInfo } from '../api/queries';
import { ModelInfoPanel } from '../components/assessment/ModelInfoPanel';
import { Card, CardBody, CardHeader } from '../components/ui/Card';
import { Alert, ErrorState, Spinner } from '../components/ui/Feedback';
import { PageHeader } from '../components/ui/PageHeader';

export function ModelInfoPage() {
  const q = useModelInfo();
  return (
    <>
      <PageHeader eyebrow="Model" title="Model information" description="The risk model currently served by the assessment engine, its evaluation and its limitations." />
      <Card>
        <CardHeader title={q.data?.model_name ?? 'Current model'} subtitle={q.data ? `Version ${q.data.model_version}` : undefined} />
        <CardBody>{q.isPending ? <Spinner /> : q.isError ? <ErrorState error={q.error} onRetry={() => void q.refetch()} /> : <ModelInfoPanel info={q.data} />}</CardBody>
      </Card>
      <Alert tone="info" className="mt-6" title="Retraining and monitoring">
        Model retraining, drift monitoring and model comparison are not available through the Kshetrapal API, so they are not offered here.
      </Alert>
    </>
  );
}
