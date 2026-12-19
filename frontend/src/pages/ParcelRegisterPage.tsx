import { Sparkles } from 'lucide-react';
import { ParcelWorkspace } from '../components/parcel/ParcelWorkspace';
import { ButtonLink } from '../components/ui/Button';
import { PageHeader } from '../components/ui/PageHeader';

export { validateParcel } from '../components/parcel/ParcelWorkspace';

export function ParcelRegisterPage() {
  return (
    <>
      <PageHeader eyebrow="Parcels" title="Register a parcel"
        description="Paste boundary coordinates or draw the parcel on the map. The Kshetrapal API validates the geometry with PostGIS and computes the official area."
        actions={
          <ButtonLink variant="secondary" to="/parcels/new-farm" icon={<Sparkles className="size-4" aria-hidden />}>
            Guided new-farm workflow
          </ButtonLink>
        } />
      <ParcelWorkspace initialTab="new" />
    </>
  );
}
