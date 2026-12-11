/** Plain-language names for the data-quality codes the API returns. */
export const ISSUE_LABEL: Record<string, string> = {
  NO_CONSENT: "No consent",
  MISSING_NAME: "No name",
  MISSING_CONTACT: "No valid email or phone",
  INVALID_EMAIL: "Email looks wrong",
  MISSING_EMAIL: "No email",
  INVALID_PHONE: "Phone looks wrong",
  MISSING_PHONE: "No phone",
  MISSING_COLLEGE: "No college",
  UNMATCHED_COLLEGE: "College not recognised",
  UNMATCHED_CITY: "City not recognised",
  UNMATCHED_STATE: "State not recognised",
  UNMATCHED_TRACK: "Track not recognised",
  UNKNOWN_GENDER: "Gender not given",
  UNKNOWN_ACCOMMODATION: "Accommodation unclear",
  UNMATCHED_STATION: "Station not recognised",
  INVALID_ARRIVAL_TIME: "Arrival time unreadable",
  MISSING_ARRIVAL: "No arrival details",
  MISSING_TEAM: "No team",
  DUPLICATE_MERGED: "Duplicate merged",
  TEAM_TOO_SMALL: "Team too small",
  TEAM_TOO_LARGE: "Team too large",
  TEAM_NO_LEADER: "No team leader",
  TEAM_MULTIPLE_LEADERS: "Several team leaders",
};

export function issueLabel(code: string): string {
  return ISSUE_LABEL[code] ?? code.toLowerCase().replaceAll("_", " ");
}

/** Field names the cleaner standardised, as people say them. */
export function fieldLabel(field: string): string {
  const named: Record<string, string> = { arrival_station: "arrival station", arrival_time: "arrival time" };
  return named[field] ?? field.replaceAll("_", " ");
}
