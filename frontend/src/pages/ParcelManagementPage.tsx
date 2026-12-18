import { Sparkles } from 'lucide-react';
import { ParcelWorkspace } from '../components/parcel/ParcelWorkspace';
import { ButtonLink } from '../components/ui/Button';
import { PageHeader } from '../components/ui/PageHeader';

export function ParcelManagementPage() {
  return (
    <>
      <PageHeader eyebrow="Administration" title="Parcel management"
        description="Find stored parcels and view their boundaries on the map, or register a new parcel. Stored parcels are never edited or deleted here."
        actions={
          <ButtonLink to="/parcels/new-farm" icon={<Sparkles className="size-4" aria-hidden />}>
            Add new farm
          </ButtonLink>
        } />
      <ParcelWorkspace initialTab="find" />
    </>
  );
}
