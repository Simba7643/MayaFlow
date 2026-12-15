import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  ArrowUpRight,
  Bookmark,
  Check,
  FileText,
  Globe2,
  LoaderCircle,
  MessageSquare,
  Newspaper,
  Plus,
  Search,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
} from "lucide-react";
import { api, listItems, post, queryString, remove } from "../lib/api";
import type { Collection } from "../lib/types";
import { useAuth } from "../contexts/AuthContext";
import { date, text } from "../lib/format";
import {
  Badge,
  Button,
  Empty,
  ErrorState,
  Loading,
  Modal,
  PageHeader,
  Pagination,
  useToast,
} from "../components/UI";
import { EntityForm } from "../components/EntityForm";
import type { IntegrationMap } from "./Settings";
interface ChatEntry {
  id: string;
  role: "user" | "assistant";
  content: string;
  draft?: Record<string, unknown>;
  confirmed?: boolean;
  error?: boolean;
}
export function AIPage() {
  const auth = useAuth(),
    toast = useToast(),
    client = useQueryClient();
  const [message, setMessage] = useState(""),
    [entries, setEntries] = useState<ChatEntry[]>([]),
    [busy, setBusy] = useState(false),
    [draft, setDraft] = useState<ChatEntry | null>(null);
  const bottom = useRef<HTMLDivElement>(null);
  const integrations = useQuery({
    queryKey: ["integrations", auth.orgId],
    queryFn: () => api<IntegrationMap>(`/orgs/${auth.orgId}/integrations`),
  });
  const usage = useQuery({
    queryKey: ["ai-usage", auth.orgId],
    queryFn: () =>
      api<{ requests: number; input_tokens: number; output_tokens: number }>(
        `/orgs/${auth.orgId}/ai/usage`,
      ),
    enabled: auth.can("ai.use"),
  });
  const enabled = integrations.data?.ai?.configured;
  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [entries, busy]);
  async function send(e: React.FormEvent) {
    e.preventDefault();
    if (!message.trim() || busy || !enabled) return;
    const prompt = message.trim();
    setEntries((a) => [
      ...a,
      { id: crypto.randomUUID(), role: "user", content: prompt },
    ]);
    setMessage("");
    setBusy(true);
    try {
      const result = await post<{
        answer: string;
        draft_task?: Record<string, unknown>;
      }>(`/orgs/${auth.orgId}/ai/chat`, {
        message: prompt,
        history: entries
          .filter((e) => !e.error)
          .slice(-12)
          .map((e) => ({ role: e.role, content: e.content.slice(0, 6000) })),
      });
      setEntries((a) => [
        ...a,
        {
          id: crypto.randomUUID(),
          role: "assistant",
          content: result.answer,
          draft: result.draft_task,
        },
      ]);
      usage.refetch();
    } catch (e) {
      setEntries((a) => [
        ...a,
        {
          id: crypto.randomUUID(),
          role: "assistant",
          content: (e as Error).message,
          error: true,
        },
      ]);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PageHeader
        eyebrow="INTELLIGENCE, WITH CONTEXT"
        title="Meet Maya AI."
        description="A little clarity for your projects, your customers, and your next step."
        actions={
          entries.length > 0 && (
            <Button
              variant="secondary"
              onClick={() => setEntries([])}
              disabled={busy}
            >
              <Plus size={16} />
              New conversation
            </Button>
          )
        }
      />
      <div className="ai-layout">
        <section className="panel ai-chat-panel">
          {integrations.isPending ? (
            <Loading rows={3} />
          ) : integrations.error ? (
            <ErrorState error={integrations.error} />
          ) : !enabled ? (
            <div className="ai-unavailable">
              <span className="ai-orb">
                <Sparkles size={34} />
              </span>
              <h2>Your business copilot is ready to connect.</h2>
              <p>
                Maya AI needs a configured AI provider before it can answer
                questions or summarize documents. Your workspace remains fully
                available.
              </p>
              <Link
                className="button button-secondary"
                to="/workspace/settings?tab=integrations"
              >
                View integration status
                <ArrowRight size={16} />
              </Link>
              <Badge tone="neutral">AI provider not configured</Badge>
            </div>
          ) : entries.length === 0 ? (
            <div className="ai-welcome">
              <span className="ai-orb">
                <Sparkles size={32} />
              </span>
              <h2>What would help you move forward?</h2>
              <p>
                Ask a business question, find the work that needs attention, or
                prepare a useful first draft.
              </p>
              <div className="ai-prompts">
                {[
                  ["Summarize our active projects", FileText],
                  ["Which tasks are overdue?", MessageSquare],
                  ["Prepare a weekly performance summary", Newspaper],
                  ["Draft a follow-up to a customer", Send],
                ].map(([prompt, Icon]) => {
                  const I = Icon as typeof FileText;
                  return (
                    <button
                      key={String(prompt)}
                      onClick={() => setMessage(String(prompt))}
                    >
                      <I size={18} />
                      <span>{String(prompt)}</span>
                      <ArrowRight size={15} />
                    </button>
                  );
                })}
              </div>
            </div>
          ) : (
            <div className="chat-messages">
              {entries.map((e) => (
                <article
                  key={e.id}
                  className={`chat-message chat-message-${e.role} ${e.error ? "chat-error" : ""}`}
                >
                  <span className="chat-avatar">
                    {e.role === "assistant" ? (
                      <Sparkles size={17} />
                    ) : (
                      auth.data?.user.name.charAt(0)
                    )}
                  </span>
                  <div>
                    <header>
                      <strong>
                        {e.role === "assistant" ? "Maya AI" : "You"}
                      </strong>
                      {e.error && (
                        <Badge tone="danger">Unable to complete</Badge>
                      )}
                    </header>
                    <p>{e.content}</p>
                    {e.draft && (
                      <div className="ai-draft">
                        <div>
                          <FileText size={20} />
                          <strong>Draft task</strong>
                          <Badge tone={e.confirmed ? "success" : "warning"}>
                            {e.confirmed ? "Created" : "Needs confirmation"}
                          </Badge>
                        </div>
                        <h4>{text(e.draft.title)}</h4>
                        <p>{text(e.draft.description, "")}</p>
                        {!e.confirmed && auth.can("tasks.write") && (
                          <Button
                            variant="secondary"
                            onClick={() => setDraft(e)}
                          >
                            Review and create task
                            <ArrowRight size={15} />
                          </Button>
                        )}
                      </div>
                    )}
                  </div>
                </article>
              ))}
              {busy && (
                <div className="chat-thinking">
                  <LoaderCircle size={17} className="spin" />
                  Maya is reviewing the context you can access…
                </div>
              )}
              <div ref={bottom} />
            </div>
          )}
          <form className="ai-composer" onSubmit={send}>
            <textarea
              aria-label="Message Maya AI"
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              disabled={!enabled || busy}
              rows={2}
              maxLength={6000}
              placeholder={
                enabled
                  ? "Ask Maya about your business…"
                  : "Connect an AI provider to start a conversation."
              }
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  e.currentTarget.form?.requestSubmit();
                }
              }}
            />
            <div>
              <span>
                <ShieldCheck size={13} /> Your workspace permissions apply
              </span>
              <Button
                type="submit"
                disabled={!enabled || !message.trim()}
                busy={busy}
                aria-label="Send message"
              >
                <Send size={17} />
              </Button>
            </div>
          </form>
        </section>
        <aside className="ai-context">
          <section className="panel">
            <span className="feature-icon">
              <ShieldCheck size={23} />
            </span>
            <h3>Helpful, with boundaries.</h3>
            <p>
              Maya sees only the workspace information your role allows you to
              read.
            </p>
            <p>
              Generated drafts are suggestions. Changes require your review and
              confirmation.
            </p>
          </section>
          <section className="panel">
            <h3>Your connected context</h3>
            {[
              ["customers.read", "Customer relationships"],
              ["projects.read", "Projects & milestones"],
              ["tasks.read", "Tasks & deadlines"],
              ["finance.read", "Business finance"],
            ]
              .filter(([p]) => auth.can(p))
              .map(([p, t]) => (
                <div className="context-item" key={p}>
                  <Check size={15} />
                  {t}
                </div>
              ))}
            <p className="field-help">
              Documents are summarized only when you select them from the
              Documents module.
            </p>
            <Link to="/workspace/documents" className="text-link">
              Open documents
              <ArrowRight size={14} />
            </Link>
          </section>
          {usage.data && (
            <section className="panel">
              <h3>Usage this month</h3>
              <p>
                <strong>{usage.data.requests}</strong> requests
              </p>
              <small className="muted">
                Usage limits are set by your plan.
              </small>
            </section>
          )}
        </aside>
      </div>
      {draft && (
        <EntityForm
          title="Review Maya’s draft task"
          initial={draft.draft}
          fields={[
            { key: "title", label: "Task title", required: true, wide: true },
            {
              key: "description",
              label: "Description",
              type: "textarea",
              wide: true,
            },
            {
              key: "priority",
              label: "Priority",
              type: "select",
              options: ["low", "medium", "high", "urgent"],
              default: "medium",
            },
            { key: "due_date", label: "Due date", type: "date" },
            {
              key: "project_id",
              label: "Project",
              type: "relation",
              source: "projects",
            },
            {
              key: "assignee_id",
              label: "Assigned to",
              type: "relation",
              source: "members",
            },
          ]}
          onClose={() => setDraft(null)}
          submitLabel="Confirm and create task"
          onSave={async (data) => {
            await post(`/orgs/${auth.orgId}/tasks`, data);
            setEntries((es) =>
              es.map((e) =>
                e.id === draft.id ? { ...e, confirmed: true } : e,
              ),
            );
            client.invalidateQueries({
              queryKey: ["resource", auth.orgId, "tasks"],
            });
            toast("Task created after your confirmation.");
          }}
        />
      )}
    </>
  );
}
interface Article {
  id?: string;
  title: string;
  description?: string;
  url: string;
  source: string;
  published_at?: string;
}
export function NewsPage() {
  const auth = useAuth(),
    toast = useToast();
  const [q, setQ] = useState(""),
    [search, setSearch] = useState(""),
    [tab, setTab] = useState("discover"),
    [savedPage, setSavedPage] = useState(1),
    [researchBusy, setResearchBusy] = useState(false),
    [research, setResearch] = useState<{
      answer: string;
      sources: Article[];
    } | null>(null);
  const query = useQuery({
    queryKey: ["news", auth.orgId, search],
    queryFn: () =>
      api<{ available: boolean; reason?: string; articles: Article[] }>(
        `/orgs/${auth.orgId}/news${queryString({ q: search })}`,
      ),
    enabled: tab === "discover",
    staleTime: 600000,
  });
  const saved = useQuery({
    queryKey: ["saved-articles", auth.orgId, savedPage],
    queryFn: () =>
      api<Collection<Article & { id: string }>>(
        `/orgs/${auth.orgId}/saved-articles?page=${savedPage}&page_size=25`,
      ),
  });
  const articles =
    tab === "saved" ? listItems(saved.data) : query.data?.articles || [];
  return (
    <>
      <PageHeader
        eyebrow="NEWS & INTELLIGENCE"
        title="Stay close to what matters."
        description="Explore industry news and save useful sources for your business."
        actions={
          auth.can("ai.use") && (
            <Button
              variant="secondary"
              busy={researchBusy}
              disabled={q.trim().length < 2}
              onClick={async () => {
                setResearchBusy(true);
                try {
                  const result = await post<{
                    answer: string;
                    sources: Article[];
                  }>(`/orgs/${auth.orgId}/ai/research`, { query: q.trim() });
                  setResearch(result);
                } catch (e) {
                  toast((e as Error).message, "error");
                } finally {
                  setResearchBusy(false);
                }
              }}
            >
              <Sparkles size={16} />
              Research with Maya
            </Button>
          )
        }
      />
      <div className="tabs">
        <button
          className={tab === "discover" ? "active" : ""}
          onClick={() => setTab("discover")}
        >
          Discover
        </button>
        <button
          className={tab === "saved" ? "active" : ""}
          onClick={() => setTab("saved")}
        >
          Saved articles<span>{saved.data?.total || 0}</span>
        </button>
      </div>
      {tab === "discover" && (
        <form
          className="news-search"
          onSubmit={(e) => {
            e.preventDefault();
            setSearch(q.trim());
          }}
        >
          <Search size={19} />
          <input
            aria-label="News search"
            placeholder="Search an industry, company, or topic…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            maxLength={200}
          />
          <Button type="submit">
            Search sources
            <ArrowRight size={15} />
          </Button>
        </form>
      )}
      {(tab === "discover" ? query.isPending : saved.isPending) ? (
        <Loading rows={5} />
      ) : (tab === "discover" ? query.error : saved.error) ? (
        <ErrorState error={tab === "discover" ? query.error : saved.error} />
      ) : tab === "discover" && !query.data?.available ? (
        <div className="panel news-unavailable">
          <Empty
            title="Your industry feed is ready to connect."
            description="A live news provider has not been configured for this deployment. Connect one to search real sources and follow your industry."
            icon={<Globe2 size={32} />}
            action={
              <Link
                className="button button-secondary"
                to="/workspace/settings?tab=integrations"
              >
                View integration status
                <ArrowRight size={16} />
              </Link>
            }
          />
        </div>
      ) : articles.length ? (
        <div className="news-grid">
          {articles.map((article, i) => (
            <article
              className="panel news-card"
              key={article.id || article.url + i}
            >
              <div className="news-source">
                <span>
                  <Newspaper size={15} />
                  {article.source}
                </span>
                <small>
                  {article.published_at
                    ? date(article.published_at)
                    : "Publication date unavailable"}
                </small>
              </div>
              <h2>
                <a
                  href={safeUrl(article.url)}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {article.title}
                </a>
              </h2>
              <p>
                {article.description ||
                  "Open the source to read the full article."}
              </p>
              <footer>
                <a
                  href={safeUrl(article.url)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-link"
                >
                  Read source
                  <ArrowUpRight size={16} />
                </a>
                {auth.can("news.write") && (
                  <button
                    className="icon-button"
                    aria-label={
                      tab === "saved" ? "Remove saved article" : "Save article"
                    }
                    onClick={async () => {
                      try {
                        if (tab === "saved")
                          await remove(
                            `/orgs/${auth.orgId}/saved-articles/${article.id}`,
                          );
                        else
                          await post(`/orgs/${auth.orgId}/saved-articles`, {
                            title: article.title,
                            url: article.url,
                            source: article.source,
                            description: article.description || "",
                            published_at: article.published_at || "",
                          });
                        await saved.refetch();
                        toast(
                          tab === "saved"
                            ? "Article removed."
                            : "Article saved.",
                        );
                      } catch (e) {
                        toast((e as Error).message, "error");
                      }
                    }}
                  >
                    {tab === "saved" ? (
                      <Trash2 size={17} />
                    ) : (
                      <Bookmark size={17} />
                    )}
                  </button>
                )}
              </footer>
            </article>
          ))}
        </div>
      ) : (
        <div className="panel">
          <Empty
            title={
              tab === "saved"
                ? "Keep the useful things close"
                : "No matching articles"
            }
            description={
              tab === "saved"
                ? "Save an article from Discover to keep it here."
                : "Try a broader topic or another industry term."
            }
            icon={<Bookmark size={27} />}
          />
        </div>
      )}
      {tab === "saved" && (
        <Pagination
          page={savedPage}
          total={saved.data?.total || 0}
          pageSize={25}
          onChange={setSavedPage}
        />
      )}{" "}
      {research && (
        <Modal
          title="Maya AI · Research brief"
          onClose={() => setResearch(null)}
          wide
        >
          <div className="modal-body">
            <div className="notice">
              <Globe2 size={18} />
              <span>
                This brief uses retrieved external sources. Review the source
                articles and publication dates before acting.
              </span>
            </div>
            <p className="pre-wrap">{research.answer}</p>
            <h3>Sources</h3>
            <ol className="research-sources">
              {research.sources.map((source, i) => (
                <li key={source.url + i}>
                  <a
                    href={safeUrl(source.url)}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    {source.title}
                    <ArrowUpRight size={13} />
                  </a>
                  <small>
                    {source.source} ·{" "}
                    {source.published_at
                      ? date(source.published_at)
                      : "Date unavailable"}
                  </small>
                </li>
              ))}
            </ol>
          </div>
        </Modal>
      )}
    </>
  );
}
export function safeUrl(value: string) {
  try {
    const u = new URL(value);
    return ["https:", "http:"].includes(u.protocol) ? u.href : "#";
  } catch {
    return "#";
  }
}
