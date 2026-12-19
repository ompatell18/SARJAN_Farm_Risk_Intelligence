import { Compass } from 'lucide-react';
import { ButtonLink } from '../components/ui/Button';
import { EmptyState } from '../components/ui/Feedback';

export function NotFoundPage() {
  return <EmptyState title="Page not found" icon={<Compass className="size-5" />} action={<ButtonLink to="/">Go to dashboard</ButtonLink>}>The address does not match any Kshetrapal screen.</EmptyState>;
}
