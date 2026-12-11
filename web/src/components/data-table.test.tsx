import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DataTable } from "./data-table";

const rows = [
  { id: "1", name: "Byte Ninjas", members: 4 },
  { id: "2", name: "Syntax Coders", members: 3 },
  { id: "3", name: "Null Pointers", members: 5 },
];
const columns = [
  { key: "name", header: "Team" },
  { key: "members", header: "Members" },
];

const names = () => screen.getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell")[0]?.textContent);

test("search filters rows and sorting toggles direction", async () => {
  render(<DataTable rows={rows} columns={columns} rowKey={(r) => r.id} searchPlaceholder="Search teams" />);
  await userEvent.click(screen.getByRole("button", { name: "Members" }));
  expect(names()).toEqual(["Syntax Coders", "Byte Ninjas", "Null Pointers"]);
  await userEvent.click(screen.getByRole("button", { name: "Members" }));
  expect(names()).toEqual(["Null Pointers", "Byte Ninjas", "Syntax Coders"]);
  await userEvent.type(screen.getByPlaceholderText("Search teams"), "syntax");
  expect(names()).toEqual(["Syntax Coders"]);
  expect(screen.getByText("1 of 3")).toBeInTheDocument();
  await userEvent.type(screen.getByPlaceholderText("Search teams"), "zzz");
  expect(screen.getByText("No matches")).toBeInTheDocument();
});
