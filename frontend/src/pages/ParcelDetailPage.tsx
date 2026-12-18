import { FilePlus2 } from 'lucide-react';
import { useMemo, useState } from 'react';
import { useParams } from 'react-router';
import { useAssessments, useCurrentUser, useParcel } from '../api/queries';
import { AssessmentTable } from '../components/assessment/AssessmentTable';
import { ParcelSummary } from '../components/parcel/ParcelSummary';
import { ButtonLink } from '../components/ui/Button';
import { Card, CardBody, CardHeader } from '../components/ui/Card';
import { EmptyState, ErrorState, SkeletonRows, Spinner } from '../components/ui/Feedback';
import { PageHeader } from '../components/ui/PageHeader';
import { ParcelMap } from '../components/map/ParcelMap';
import type { BasemapId } from '../components/map/basemaps';
import { canAccess } from '../lib/access';
import { parseWkt } from '../lib/geo';

export function ParcelDetailPage() {
  const { parcelId = '' } = useParams();
  const parcel = useParcel(parcelId);
  const me = useCurrentUser();
  const history = useAssessments({ parcelId, size: 20 });
  const [layer, setLayer] = useState<BasemapId>('satellite');
  const geometry = useMemo(() => (parcel.data ? parseWkt(parcel.data.boundaryWkt).geometry : null), [parcel.data]);
  return (
    <>
      <PageHeader eyebrow="Parcel" title={parcelId}
        actions={canAccess(me.data?.roles, 'createAssessment') && parcel.isSuccess
          ? <ButtonLink to={`/assessments/new?parcelId=${encodeURIComponent(parcelId)}`} icon={<FilePlus2 className="size-4" />}>New assessment</ButtonLink> : undefined} />
      <Card className="mb-6">
        <CardHeader title="Parcel record" />
        <CardBody>
          {parcel.isPending ? <Spinner /> : parcel.isError
            ? (parcel.error && 'isNotFound' in parcel.error && (parcel.error as { isNotFound: boolean }).isNotFound
              ? <EmptyState title="Parcel not registered">No stored parcel has the ID “{parcelId}”. A parcel must be registered before it can be assessed.</EmptyState>
              : <ErrorState error={parcel.error} onRetry={() => void parcel.refetch()} />)
            : <ParcelSummary parcel={parcel.data} showWkt />}
        </CardBody>
      </Card>
      {parcel.isSuccess && (
        <ParcelMap className="mb-6 h-[24rem]" geometry={geometry} basemap={layer} onBasemapChange={setLayer} fitKey={parcel.data.parcelId}
          emptyMessage="The stored boundary could not be drawn." />
      )}
      <Card>
        <CardHeader title="Assessments of this parcel" subtitle="Newest first, up to 20" />
        {history.isPending ? <SkeletonRows /> : history.isError ? <CardBody><ErrorState error={history.error} /></CardBody>
          : history.data.items.length === 0 ? <EmptyState title="No assessments for this parcel yet" />
          : <AssessmentTable items={history.data.items} />}
      </Card>
    </>
  );
}
