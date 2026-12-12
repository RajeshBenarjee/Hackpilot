import { useState } from "react";
import { type Proposal, useProposals, useSettings } from "@/api/queries";
import { DataTable } from "@/components/data-table";
import { EmptyState, PageHeader, QueryView } from "@/components/page";
import { ProposalDialog } from "@/components/proposal-dialog";
import { kindLabel, StatusBadge } from "@/components/status";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { formatDateTime } from "@/lib/utils";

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
            <button type="button" className="text-left font-medium hover:text-[#c4b5fd] hover:underline" onClick={() => onOpen(p)}>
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
        description="Messages, posts and plans wait here until you approve them."
      />
      {settings.data?.auto_approve && (
        <p className="mb-4 rounded-xl border border-amber/40 bg-amber/[0.07] p-3 text-sm">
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
