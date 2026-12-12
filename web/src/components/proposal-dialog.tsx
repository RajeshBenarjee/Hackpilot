import { Check, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { type Proposal, useDecide } from "@/api/queries";
import { useSession } from "@/api/session";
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
import { formatDateTime } from "@/lib/utils";

/** Review one proposal; approving runs it (emails, posts, plans), so it always asks here first. */
export function ProposalDialog({
  proposal,
  onClose,
  startRejecting = false,
}: {
  proposal: Proposal;
  onClose: () => void;
  startRejecting?: boolean;
}) {
  const me = useSession().data;
  const decide = useDecide();
  const [rejecting, setRejecting] = useState(startRejecting);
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
          {proposal.error && <span className="text-sm text-[#f87171]">{proposal.error}</span>}
        </div>
        {proposal.summary && (
          <section aria-label="What changes">
            <p className="mb-1 text-sm font-medium">What changes</p>
            <p className="rounded-lg border bg-sidebar p-3 text-sm whitespace-pre-wrap">{proposal.summary}</p>
          </section>
        )}
        <details className="group">
          <summary className="cursor-pointer text-sm font-medium text-[#c4b5fd]">Details</summary>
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
