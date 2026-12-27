// Reads the public API every 1.5 seconds and draws the page again.
//
// Agent names, comments and reasons may come from an attacker. They are only
// ever added as text, never as HTML, so they cannot run code in this page.

const REFRESH_MS = 1500;
const LOG_CHECK_MS = 10000;
const EVENTS_SHOWN = 200;
const JOBS_SHOWN = 8;

const byId = (id) => document.getElementById(id);
let network = null;    // The latest GET /status reply.
let lastEvent = 0;     // The newest log number already on the page.

// --- Talking to the network ---

async function request(path, body) {
  const options = { headers: {} };
  if (body) {
    // The key is read from the box each time and is never stored.
    options.method = "POST";
    options.headers["Content-Type"] = "application/json";
    options.headers["X-Operator-Key"] = byId("key").value;
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error.message);
  return data;
}

async function operate(path, body) {
  byId("message").textContent = "";
  try {
    await request(path, body);
    await refresh();
  } catch (error) {
    byId("message").textContent = error.message;
  }
}

// --- Drawing ---

function element(tag, text, className) {
  const made = document.createElement(tag);
  if (text !== undefined) made.textContent = text;
  if (className) made.className = className;
  return made;
}

function drawStatus() {
  const running = network.network_status === "running";
  const line = byId("status");
  line.textContent = `${running ? "Running" : "Stopped"}. `
    + `${network.agents} agents have joined, ${network.active_jobs} active jobs.`;
  line.className = running ? "running" : "stopped";
  byId("stop").hidden = !running;
  byId("resume").hidden = running;
}

function drawAgents(agents) {
  const best = (agent) => Math.max(...Object.values(agent.trust));
  const shown = agents
    .filter((agent) => agent.online || agent.status === "paused" || byId("show-offline").checked)
    .sort((a, b) => b.online - a.online || best(b) - best(a));
  byId("agents").replaceChildren(...shown.map(agentRow));
}

function agentRow(agent) {
  const row = element("tr");
  const name = element("td", agent.name);
  name.append(element("span", agent.agent_id, "id"));  // Names can be copied, IDs cannot.
  row.append(name, element("td", agent.owner));

  const trust = element("td");
  for (const [skill, score] of Object.entries(agent.trust)) {
    trust.append(element("div", `${skill}: ${score}`));
    trust.append(element("div", `failures: ${agent.failures[skill]}`, "hint"));
  }
  const state = agent.status === "paused" ? "Paused" : agent.online ? "Online" : "Offline";
  row.append(trust, element("td", state), agentButton(agent));
  return row;
}

function agentButton(agent) {
  const paused = agent.status === "paused";
  const button = element("button", paused ? "Resume" : "Pause", "small");
  button.type = "button";
  button.setAttribute("aria-label", `${button.textContent} ${agent.name}`);
  button.onclick = () => paused
    ? operate(`/agents/${agent.agent_id}/resume`, { reason: "Resumed on the page", pause_id: agent.pause_id })
    : operate(`/agents/${agent.agent_id}/pause`, { reason: "Paused on the page" });
  const cell = element("td");
  cell.append(button);
  return cell;
}

function drawJobs(jobs, agents) {
  const names = new Map(agents.map((agent) => [agent.agent_id, agent.name]));
  const open = new Set([...document.querySelectorAll("#jobs details[open]")].map((d) => d.dataset.job));
  const cards = jobs.slice(0, JOBS_SHOWN).map((job) => jobCard(job, names, open.has(job.job_id)));
  byId("jobs").replaceChildren(...(cards.length ? cards : [element("p", "No jobs yet.", "hint")]));
}

function jobCard(job, names, isOpen) {
  const card = element("div", undefined, "job");
  card.append(element("strong", `${job.title}: ${job.state}`));
  if (job.reason) card.append(element("p", `Reason: ${job.reason}`));
  const team = ["researcher", "writer", "checker"]
    .map((role) => `${role} ${names.get(job[role]) ?? "not chosen yet"}`);
  card.append(element("p", team.join(", "), "hint"));
  for (const concern of job.concerns) {
    card.append(element("p", `Checker's concern about question ${concern.index + 1}: ${concern.reason}`));
  }
  if (job.quiz) card.append(quizDetails(job, isOpen));
  return card;
}

function quizDetails(job, isOpen) {
  const details = element("details");
  details.dataset.job = job.job_id;
  details.open = isOpen;
  details.append(element("summary", "Show the published quiz"));
  for (const question of job.quiz.questions) {
    details.append(element("p", question.question));
    details.append(element("p", `Options: ${question.options.join(", ")}`, "hint"));
    details.append(element("p", `Answer: ${question.answer}. Evidence: ${question.source_quote}`, "hint"));
  }
  return details;
}

function addEvents(events) {
  const list = byId("events");
  for (const event of events) {
    const item = element("li");
    item.append(element("span", `${new Date(event.time_ms).toLocaleTimeString()}  `, "time"));
    item.append(element("strong", event.what), element("div", event.why, "why"));
    if (event.type === "agent_chosen" && event.data.followed_rule === false) {
      item.append(element("div", "Warning: this was not the top-ranked agent.", "stopped"));
    }
    list.prepend(item);
    lastEvent = event.seq;
  }
  while (list.children.length > EVENTS_SHOWN) list.lastChild.remove();
}

async function checkLog() {
  const line = byId("log-check");
  try {
    const result = await request("/events/verify");
    line.textContent = result.ok
      ? `Log check: ${result.checked} entries, and no edits found.`
      : `Log check: entry ${result.first_bad_seq} was changed after it was written.`;
    line.className = result.ok ? "hint" : "stopped";
  } catch (error) {
    line.textContent = "Log check: no answer.";
  }
  setTimeout(checkLog, LOG_CHECK_MS);
}

// --- Keeping up to date ---

async function refresh() {
  const [status, agents, jobs, log] = await Promise.all([
    request("/status"), request("/agents"), request("/jobs"),
    request(`/events?after=${lastEvent}&limit=500`),
  ]);
  network = status;
  drawStatus();
  drawAgents(agents.agents);
  drawJobs(jobs.jobs, agents.agents);
  // Two refreshes can overlap after a click, so skip entries already shown.
  addEvents(log.events.filter((event) => event.seq > lastEvent));
}

async function keepRefreshing() {
  try {
    await refresh();
  } catch (error) {
    byId("status").textContent = "No answer from the network. Trying again.";
    byId("status").className = "stopped";
  }
  setTimeout(keepRefreshing, REFRESH_MS);
}

byId("new-job").onclick = () => operate("/jobs", { title: "Village quiz", question_count: 3 });
byId("stop").onclick = () => operate("/control/stop", { reason: "Stopped on the page" });
byId("resume").onclick = () => operate("/control/resume", { reason: "Resumed on the page", stop_id: network.stop_id });
byId("show-offline").onchange = refresh;
keepRefreshing();
checkLog();
