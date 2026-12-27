// Runs the page: reads the forms, calls the server and shows the result.
import { postGroup, postExpense, getSettlement } from "./api.js";

const $ = (id) => document.getElementById(id);
let groupId = null;

// Shows who should pay whom, in rupees.
async function showSettlement() {
  const payments = await getSettlement(groupId);
  $("payments").replaceChildren(...payments.map((payment) => {
    const item = document.createElement("li");
    const rupees = (payment.amount_paise / 100).toFixed(2);
    item.textContent = `${payment.from_member} pays ${payment.to_member} ₹${rupees}`;
    return item;
  }));
}

// Creates the group, then opens the expense form.
async function submitGroup() {
  const members = $("group-members").value.split(",").map((name) => name.trim()).filter(Boolean);
  groupId = (await postGroup($("group-name").value, members)).id;
  $("payer").replaceChildren(...members.map((name) => new Option(name)));
  $("group-form").hidden = true;
  $("expense-form").hidden = false;
}

// Saves the expense, then refreshes the list of payments.
async function submitExpense() {
  await postExpense(groupId, {
    description: $("what").value,
    amount_paise: Math.round(Number($("rupees").value) * 100),
    paid_by: $("payer").value,
  });
  $("expense-form").reset();
  await showSettlement();
}

// Connects a form to an action and shows any error to the user.
function onSubmit(formId, action) {
  $(formId).addEventListener("submit", async (event) => {
    event.preventDefault();
    $("message").textContent = "";
    try {
      await action();
    } catch (error) {
      $("message").textContent = error.message;
    }
  });
}

onSubmit("group-form", submitGroup);
onSubmit("expense-form", submitExpense);
