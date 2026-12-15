import {DiscoveryMeta} from './DiscoveryMeta';
import { Bookmark, BriefcaseBusiness, MapPin, X } from 'lucide-react';
import { sampleDetails } from './demo';
import type { Listing, WorkMode } from './types';

const money = new Intl.NumberFormat('en-IN');
const workModes: Record<WorkMode, string> = { remote: 'Remote', onsite: 'On-site', hybrid: 'Hybrid' };

export function stipend(listing: Listing): string {
  const { stipend_min_inr: min, stipend_max_inr: max } = listing;
  if (min === null && max === null) return 'Stipend undisclosed';
  if (min === 0 && (max === 0 || max === null)) return 'Unpaid';
  if (min === null) return `Up to ₹${money.format(max!)}/mo`;
  return max !== null && max !== min
    ? `₹${money.format(min)}–${money.format(max)}/mo`
    : `₹${money.format(min)}/mo`;
}

function applicationUrl(value: string): string | null {
  try {
    const url = new URL(value);
    return /^(https?):$/.test(url.protocol) ? url.href : null;
  } catch {
    return null;
  }
}

interface Props {
  listing: Listing;
  reasons: string[];
  demo: boolean;
  saved: boolean;
  pending: boolean;
  onSave: () => void;
  onDismiss: () => void;
  onApply: () => void;
}

export function ListingCard({ listing, reasons, demo, saved, pending, onSave, onDismiss, onApply }: Props) {
  const style = demo ? sampleDetails(listing.internship_id) : undefined;
  const url = demo ? null : applicationUrl(listing.apply_url);
  const initials = style?.initials ?? listing.company.trim().slice(0, 1).toUpperCase();
  const location = listing.location?.replace(/\b\w/g, (letter) => letter.toUpperCase());
  return (
    <article className="listing-card">
      <div className="listing-heading">
        <span className={`company-mark ${style?.colour ?? 'iris'}`} aria-hidden="true">{initials}</span>
        <div className="listing-name">
          <h3>{listing.title}</h3>
          <p>{listing.company}</p>
        </div>
      </div>
    <DiscoveryMeta job={listing}/>
      <div className="listing-meta">
        {location && <span><MapPin size={14} />{location}</span>}
        {listing.work_mode && <span><BriefcaseBusiness size={14} />{workModes[listing.work_mode]}</span>}
        <span className="stipend">{stipend(listing)}</span>
      </div>
      {reasons.length > 0 && <div className="match-reasons">
        <span className="match-label">Why it fits</span>
        <p>{reasons.join(' · ')}</p>
      </div>}
      <div className="card-actions">
        <button type="button" className="small-button" disabled={pending || saved} onClick={onSave} aria-label={saved ? `${listing.title} saved` : `Save ${listing.title}`}>
          <Bookmark size={15} fill={saved ? 'currentColor' : 'none'} />{saved ? 'Saved' : 'Save'}
        </button>
        <button type="button" className="small-button dismiss" disabled={pending} onClick={onDismiss} aria-label={`Dismiss ${listing.title}`}>
          <X size={16} />Dismiss
        </button>
        {demo ? <button type="button" className="apply" onClick={onApply}>View sample</button>
          : url && <a className="apply" href={url} target="_blank" rel="noopener noreferrer" onClick={onApply}>Apply<span className="sr-only"> to {listing.title} (opens a new tab)</span></a>}
      </div>
    </article>
  );
}
