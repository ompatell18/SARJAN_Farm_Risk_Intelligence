import { ParcelWorkspace } from '../components/parcel/ParcelWorkspace';
import { PageHeader } from '../components/ui/PageHeader';

export { validateParcel } from '../components/parcel/ParcelWorkspace';

export function ParcelRegisterPage() {
  return (
    <>
      <PageHeader eyebrow="Parcels" title="Register a parcel"
        description="Paste boundary coordinates or draw the parcel on the map. The SARJAN API validates the geometry with PostGIS and computes the official area." />
      <ParcelWorkspace initialTab="new" />
    </>
  );
}
