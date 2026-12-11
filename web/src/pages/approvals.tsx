import { Check, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { type Proposal, useDecide, useProposals, useSettings } from "@/api/queries";
import { useSession } from "@/api/session";
import { DataTable } from "@/components/data-table";
import { EmptyState, PageHeader, QueryView } from "@/components/page";
import { PayloadView } from "@/components/payload";
import { kindLabel, StatusBadge } from "@/components/status";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { formatDateTime } from "@/lib/utils";

function ProposalDialog({ proposal, onClose }: { proposal: Proposal; onClose: () => void }) {
  const me = useSession().data;
  const decide = useDecide();
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const pending = proposal.status === "PENDING";
  const by = me?.name || me?.email || "organizer";

  const run = (approve: boolean) =>
    decide.mutate(
      { id: proposal.id, approve, by, reason: approve ? "" : reason },
      {
        onSuccess: (done) => {
          if (done.status === "FAILED") toast.error(`Approved, but it failed: ${done.error}`);
          else toast.success(approve ? `Approved: ${done.title}` : `Rejected: ${done.title}`);
          onClose();
        },
        onError: (e) => toast.error(e.message),
      },
    );

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{proposal.title}</DialogTitle>
          <DialogDescription>
            {kindLabel(proposal.kind)}, proposed {formatDateTime(proposal.created_at)}
            {proposal.decided_at && <>; decided {formatDateTime(proposal.decided_at)} by {proposal.decided_by}</>}
          </DialogDescription>
        </DialogHeader>
        <div className="flex items-center gap-2">
          <StatusBadge status={proposal.status} />
          {proposal.result && <span className="text-sm text-muted-foreground">{proposal.result}</span>}
          {proposal.error && <span className="text-sm text-escalated">{proposal.error}</span>}
        </div>
        {proposal.summary && (
          <section aria-label="What changes">
            <p className="mb-1 text-sm font-medium">What changes</p>
            <p className="rounded-md bg-muted/60 p-3 text-sm whitespace-pre-wrap">{proposal.summary}</p>
          </section>
        )}
        <details className="group">
          <summary className="cursor-pointer text-sm font-medium text-primary">Details</summary>
          <div className="mt-3">
            <PayloadView payload={proposal.payload} />
          </div>
        </details>
        {pending && rejecting && (
          <div className="space-y-2">
            <Label htmlFor="reason">Why reject? (optional, kept in the audit log)</Label>
            <Textarea id="reason" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} />
          </div>
        )}
        {pending && (
          <DialogFooter>
            {rejecting ? (
              <>
                <Button variant="ghost" onClick={() => setRejecting(false)}>
                  Back
                </Button>
                <Button variant="destructive" onClick={() => run(false)} disabled={decide.isPending}>
                  <X /> Reject
                </Button>
              </>
            ) : (
              <>
                <Button variant="outline" onClick={() => setRejecting(true)}>
                  Reject…
                </Button>
                <Button onClick={() => run(true)} disabled={decide.isPending}>
                  <Check /> {decide.isPending ? "Running…" : "Approve"}
                </Button>
              </>
            )}
          </DialogFooter>
        )}
      </DialogContent>
    </Dialog>
  );
}

function ProposalTable({ rows, onOpen }: { rows: Proposal[]; onOpen: (p: Proposal) => void }) {
  return (
    <DataTable
      rows={rows}
      rowKey={(p) => p.id}
      searchPlaceholder="Search proposals"
      initialSort={{ key: "created_at", desc: true }}
      columns={[
        {
          key: "title",
          header: "Proposal",
          cell: (p) => (
            <button type="button" className="text-left font-medium text-primary hover:underline" onClick={() => onOpen(p)}>
              {p.title}
            </button>
          ),
        },
        { key: "kind", header: "Type", className: "hidden md:table-cell", value: (p) => kindLabel(p.kind) },
        { key: "created_at", header: "Proposed", className: "hidden sm:table-cell", cell: (p) => formatDateTime(p.created_at) },
        { key: "status", header: "Status", cell: (p) => <StatusBadge status={p.status} /> },
        {
          key: "open",
          header: "",
          sortable: false,
          className: "hidden text-right sm:table-cell",
          cell: (p) => (
            <Button size="sm" variant={p.status === "PENDING" ? "default" : "ghost"} onClick={() => onOpen(p)}>
              {p.status === "PENDING" ? "Review" : "View"}
            </Button>
          ),
        },
      ]}
    />
  );
}

export function ApprovalsPage() {
  const all = useProposals();
  const settings = useSettings();
  const [open, setOpen] = useState<Proposal | null>(null);

  return (
    <>
      <PageHeader
        title="Approvals"
        description="Anything that reaches people or commits rooms, vehicles or judges waits here until you approve it."
      />
      {settings.data?.auto_approve && (
        <p className="mb-4 rounded-lg border border-amber/50 bg-amber/10 p-3 text-sm">
          Auto-approve is on: new proposals run immediately and appear under Decided. Set{" "}
          <code>AUTO_APPROVE=false</code> and restart the server to review them first.
        </p>
      )}
      <QueryView query={all}>
        {(proposals) => {
          const waiting = proposals.filter((p) => p.status === "PENDING");
          const decided = proposals.filter((p) => p.status !== "PENDING");
          return (
            <Tabs defaultValue="waiting">
              <TabsList>
                <TabsTrigger value="waiting">Waiting ({waiting.length})</TabsTrigger>
                <TabsTrigger value="decided">Decided ({decided.length})</TabsTrigger>
              </TabsList>
              <TabsContent value="waiting">
                {waiting.length === 0 ? (
                  <EmptyState title="Nothing waiting">New room plans, pickups, posts and other actions will appear here.</EmptyState>
                ) : (
                  <ProposalTable rows={waiting} onOpen={setOpen} />
                )}
              </TabsContent>
              <TabsContent value="decided">
                <ProposalTable rows={decided} onOpen={setOpen} />
              </TabsContent>
            </Tabs>
          );
        }}
      </QueryView>
      {open && <ProposalDialog proposal={open} onClose={() => setOpen(null)} />}
    </>
  );
}
