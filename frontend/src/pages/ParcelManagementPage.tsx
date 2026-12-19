import { MapPinned, Sparkles } from 'lucide-react';
import { ButtonLink } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { EmptyState } from '../components/ui/Feedback';
import { PageHeader } from '../components/ui/PageHeader';

export function ParcelManagementPage() {
  return (
    <>
      <PageHeader eyebrow="Administration" title="Parcel management"
        description="Start the guided five-stage workflow to register a new farm parcel, run live agricultural indicator analysis, and record an assessment."
        actions={
          <ButtonLink to="/parcels/new-farm" icon={<Sparkles className="size-4" aria-hidden />}>
            Add new farm
          </ButtonLink>
        } />
      <Card>
        <EmptyState
          icon={<MapPinned className="size-5" />}
          title="Register a new farm parcel"
          action={
            <ButtonLink to="/parcels/new-farm" icon={<Sparkles className="size-4" aria-hidden />}>
              Add new farm
            </ButtonLink>
          }
        >
          Click Add new farm to open the 5-stage workflow: mark the farm boundary, enter farm and loan details, review agricultural indicators, inspect the 59-feature AI risk &amp; SHAP explanation, and record your decision.
        </EmptyState>
      </Card>
    </>
  );
}
