import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, Bell, Check, CheckCheck, Settings2 } from "lucide-react";
import { api, listItems, patch, post, queryString } from "../lib/api";
import type { Collection, RecordRow } from "../lib/types";
import { useAuth } from "../contexts/AuthContext";
import { relativeDate, text } from "../lib/format";
import {
  Button,
  Empty,
  ErrorState,
  Loading,
  PageHeader,
  Pagination,
  useToast,
} from "../components/UI";
export function NotificationsPage({ portalOrgId }: { portalOrgId?: string }) {
  const auth = useAuth(),
    toast = useToast(),
    client = useQueryClient();
  const orgId = portalOrgId || auth.orgId;
  const [unread, setUnread] = useState(false),
    [page, setPage] = useState(1);
  const base = `/${portalOrgId ? "portal" : "orgs"}/${orgId}/notifications`;
  const query = useQuery({
    queryKey: ["notifications", orgId, unread, page],
    queryFn: () =>
      api<Collection<RecordRow> & { unread_count: number }>(
        base +
          queryString({ page, page_size: 20, unread: unread ? "true" : "" }),
      ),
  });
  const refresh = () =>
    client.invalidateQueries({ queryKey: ["notifications", orgId] });
  return (
    <>
      <PageHeader
        eyebrow="STAY IN THE LOOP"
        title="Notifications"
        description="The updates that keep your work connected."
        actions={
          <>
            {!portalOrgId && (
              <Link
                to="/workspace/settings?tab=preferences"
                className="button button-secondary"
              >
                <Settings2 size={16} />
                Preferences
              </Link>
            )}
            <Button
              variant="secondary"
              onClick={async () => {
                try {
                  await post(base + "/read-all", {});
                  await refresh();
                  toast("All notifications marked as read.");
                } catch (e) {
                  toast((e as Error).message, "error");
                }
              }}
            >
              <CheckCheck size={17} />
              Mark all as read
            </Button>
          </>
        }
      />
      <div className="tabs">
        <button
          className={!unread ? "active" : ""}
          onClick={() => {
            setUnread(false);
            setPage(1);
          }}
        >
          All updates
        </button>
        <button
          className={unread ? "active" : ""}
          onClick={() => {
            setUnread(true);
            setPage(1);
          }}
        >
          Unread<span>{query.data?.unread_count || 0}</span>
        </button>
      </div>
      <div className="panel">
        {query.isPending ? (
          <Loading />
        ) : query.error ? (
          <ErrorState error={query.error} />
        ) : listItems(query.data).length ? (
          <>
            <div className="notification-list">
              {listItems(query.data).map((n) => (
                <article key={n.id} className={!n.is_read ? "unread" : ""}>
                  <span className="notification-icon">
                    <Bell size={19} />
                  </span>
                  <div>
                    <header>
                      <strong>{text(n.title)}</strong>
                      <small>{relativeDate(n.created_at)}</small>
                    </header>
                    <p>{text(n.body, "")}</p>
                    {typeof n.link === "string" &&
                      n.link.startsWith("/") &&
                      !n.link.startsWith("//") && (
                        <Link
                          to={
                            portalOrgId && n.link.startsWith("/workspace")
                              ? "/portal"
                              : n.link
                          }
                          className="text-link"
                        >
                          View update
                          <ArrowUpRight size={14} />
                        </Link>
                      )}
                  </div>
                  <button
                    className="icon-button"
                    aria-label={n.is_read ? "Mark as unread" : "Mark as read"}
                    onClick={async () => {
                      try {
                        await patch(`${base}/${n.id}`, { is_read: !n.is_read });
                        await refresh();
                      } catch (e) {
                        toast((e as Error).message, "error");
                      }
                    }}
                  >
                    {n.is_read ? <CheckCheck size={18} /> : <Check size={18} />}
                  </button>
                </article>
              ))}
            </div>
            <Pagination
              page={page}
              total={query.data?.total || 0}
              pageSize={20}
              onChange={setPage}
            />
          </>
        ) : (
          <Empty
            title={
              unread ? "You’re all caught up" : "A clear view of what’s next"
            }
            description={
              unread
                ? "There are no unread updates right now."
                : "Your workspace notifications will appear here."
            }
            icon={<Bell size={28} />}
          />
        )}
      </div>
    </>
  );
}
