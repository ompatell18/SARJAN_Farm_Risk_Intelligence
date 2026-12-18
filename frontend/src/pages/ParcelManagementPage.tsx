import { ParcelWorkspace } from '../components/parcel/ParcelWorkspace';
import { PageHeader } from '../components/ui/PageHeader';

export function ParcelManagementPage() {
  return (
    <>
      <PageHeader eyebrow="Administration" title="Parcel management"
        description="Find stored parcels and view their boundaries on the map, or register a new parcel. Stored parcels are never edited or deleted here." />
      <ParcelWorkspace initialTab="find" />
    </>
  );
}
