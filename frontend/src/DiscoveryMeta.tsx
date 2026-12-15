import type {Listing} from './types';

const date = (value: string) => new Date(value).toLocaleDateString('en-IN', {timeZone:'Asia/Kolkata',day:'numeric',month:'short',year:'numeric'});
const labels: Record<string,string> = {greenhouse:'Greenhouse',lever:'Lever',ashby:'Ashby',smartrecruiters:'SmartRecruiters'};

export function DiscoveryMeta({job}:{job:Listing}) {
  if (!job.source || !job.last_seen_at) return null;
  const provider = job.source.split(':')[0];
  const status = job.missing_since ? 'Missing from latest feed' :
    job.lifecycle === 'stale' ? 'Check availability' :
    job.lifecycle === 'active' ? 'Listed at last check' : 'Availability unconfirmed';
  const checked = job.last_verified_at || job.last_seen_at;
  return <p className="op-note">
    {labels[provider] || provider} &middot; <strong>{status}</strong>
    <br/>Last seen <time dateTime={checked}>{date(checked)}</time>
    {job.posted_at && <> &middot; Posted {date(job.posted_at)}</>}
    {job.duration_months && <> &middot; {job.duration_months} months</>}
  </p>;
}
