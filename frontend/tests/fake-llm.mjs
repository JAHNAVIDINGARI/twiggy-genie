// A stand-in for a language model, for browser tests only. It follows fixed rules, so it says
// nothing about how well a real model does. It speaks the OpenAI chat completions format.
import { createServer } from "node:http";

const call = (name, args) => ({
  role: "assistant",
  content: null,
  tool_calls: [{ id: `call_${name}`, type: "function", function: { name, arguments: JSON.stringify(args) } }],
});
const say = (content) => ({ role: "assistant", content });

function answer(messages) {
  const last = messages.at(-1);
  const user = messages.findLast((m) => m.role === "user").content.split("</app_state>").at(-1);
  if (last.role === "tool") {
    const result = JSON.parse(last.content);
    const previous = messages.at(-2).tool_calls[0].function.name;
    if (result.error) return say(result.error.message);
    if (previous === "search_restaurants" && /order/i.test(user)) {
      const dish = result.restaurants[0].dishes[0];
      const quantity = Number(user.match(/\b\d+\b/)?.[0] ?? 1);
      return call("add_to_cart", { dish_id: dish.dish_id, quantity });
    }
    if (previous === "add_to_cart") return call("preview_order", {});
    if (previous === "preview_order") return say(`The total is ₹${result.total}. Shall I place the order?`);
    return say("Here is what I found.");
  }
  if (/something nice/i.test(user)) return say("Would you like something light or filling?");
  return call("search_restaurants", { query: user.match(/dosa|biryani|paneer/i)?.[0] });
}

createServer(async (request, response) => {
  let body = "";
  for await (const chunk of request) body += chunk;
  const message = request.method === "POST" ? answer(JSON.parse(body).messages) : null;
  response.setHeader("Content-Type", "application/json");
  response.end(JSON.stringify({ choices: [{ message }], usage: { prompt_tokens: 0, completion_tokens: 0 } }));
}).listen(8932, "127.0.0.1");
