import { useAuditLog, useSettings } from "@/api/queries";
import { DataTable } from "@/components/data-table";
import { PageHeader, QueryView } from "@/components/page";
import { kindLabel, StatusBadge } from "@/components/status";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatDateTime } from "@/lib/utils";

export function AuditPage() {
  const audit = useAuditLog();
  return (
    <>
      <PageHeader title="Audit log" description="Every approved, failed or rejected proposal, with who decided it." />
      <QueryView query={audit}>
        {(entries) => (
          <DataTable
            rows={entries}
            rowKey={(e) => `${e.proposal_id}-${e.at}`}
            searchPlaceholder="Search the log"
            empty="No decisions yet."
            initialSort={{ key: "at", desc: true }}
            columns={[
              { key: "at", header: "When", cell: (e) => formatDateTime(e.at) },
              { key: "title", header: "Proposal" },
              { key: "kind", header: "Type", value: (e) => kindLabel(e.kind) },
              { key: "outcome", header: "Outcome", cell: (e) => <StatusBadge status={e.outcome} /> },
              { key: "actor", header: "By" },
              { key: "detail", header: "Result", className: "max-w-md", cell: (e) => <span className="line-clamp-2">{e.detail}</span> },
            ]}
          />
        )}
      </QueryView>
    </>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-4 border-b py-2 text-sm last:border-0">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="text-right font-medium">{children}</dd>
    </div>
  );
}

function OnOff({ on, yes = "Connected", no = "Not connected" }: { on: boolean; yes?: string; no?: string }) {
  return <Badge tone={on ? "confirmed" : "neutral"}>{on ? yes : no}</Badge>;
}

export function SettingsPage() {
  const settings = useSettings();
  return (
    <>
      <PageHeader
        title="Settings"
        description="Read-only. Change these in the server's .env file and restart it."
      />
      <QueryView query={settings}>
        {(s) => (
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Event</CardTitle>
              </CardHeader>
              <CardContent>
                <dl>
                  <Row label="Name">{s.event_name}</Row>
                  <Row label="Dates">{s.event_dates}</Row>
                  <Row label="Judging rooms">{s.judging_rooms.join(", ")}</Row>
                  <Row label="Judges per room">{s.judges_per_room}</Row>
                  <Row label="Tie-break criterion">{s.judging_main_criterion}</Row>
                </dl>
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>How it runs</CardTitle>
              </CardHeader>
              <CardContent>
                <dl>
                  <Row label="Mode">{s.mode === "fake" ? "Demo (synthetic data, nothing is sent)" : "Live"}</Row>
                  <Row label="Approvals">{s.auto_approve ? "Automatic" : "Wait for an organizer"}</Row>
                  <Row label="Arrival calls">{s.call_channel === "telegram_link" ? "Telegram talk links" : "Phone calls"}</Row>
                  <Row label="Email">{s.email === "outbox" ? "Written to the outbox folder" : "Sent by SMTP"}</Row>
                  <Row label="Google Sheet"><OnOff on={s.google_sheet} /></Row>
                  <Row label="Telegram"><OnOff on={s.telegram} /></Row>
                  <Row label="AI text (NVIDIA)"><OnOff on={s.llm} yes="On" no="Templates" /></Row>
                  <Row label="Web sign-in"><OnOff on={s.sign_in} yes="On" no="Off" /></Row>
                </dl>
              </CardContent>
            </Card>
          </div>
        )}
      </QueryView>
    </>
  );
}
