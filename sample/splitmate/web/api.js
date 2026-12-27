// Talks to the server. Every network call of the page is in this file.

async function readReply(response) {
  const body = await response.json();
  if (!response.ok) throw new Error(typeof body.detail === "string" ? body.detail : "Please check the form");
  return body;
}

function sendJson(data) {
  return { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) };
}

// Asks the server to create a group.
export async function postGroup(name, members) {
  return readReply(await fetch("/api/groups", { ...sendJson({ name, members }), method: "POST" }));
}

// Sends one expense to the server.
export async function postExpense(groupId, expense) {
  return readReply(await fetch(`/api/groups/${groupId}/expenses`, { ...sendJson(expense), method: "POST" }));
}

// Asks the server which payments settle the group.
export async function getSettlement(groupId) {
  return readReply(await fetch(`/api/groups/${groupId}/settlement`));
}
