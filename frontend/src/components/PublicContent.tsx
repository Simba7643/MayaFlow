import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { ArrowRight, ArrowUpRight, FileText } from "lucide-react";
import { api, listItems, queryString } from "../lib/api";
import type { Collection, RecordRow } from "../lib/types";
import { date, label, text } from "../lib/format";
import { Empty, ErrorState, Loading, Pagination } from "./UI";
export function usePublicContent(kind: string, page = 1) {
  return useQuery({
    queryKey: ["public-content", kind, page],
    queryFn: () =>
      api<Collection<RecordRow>>(
        `/public/content${queryString({ kind, page, page_size: 25 })}`,
      ),
    staleTime: 60000,
  });
}
export function Announcement() {
  const query = usePublicContent("announcement");
  const first = listItems(query.data)[0];
  return (
    <div className="announcement">
      <span>
        {first ? text(first.title) : "A clearer way to run your business."}
      </span>
      <Link to={first ? "/updates?kind=announcement" : "/product"}>
        {first ? "Read the announcement" : "Meet MayaFlow"}
        <ArrowRight size={13} />
      </Link>
    </div>
  );
}
export function PublicSupport() {
  const query = usePublicContent("support");
  const items = listItems(query.data);
  return items.length ? (
    <section className="public-support">
      {items.map((item) => (
        <article key={item.id}>
          <h3>{text(item.title)}</h3>
          <p className="pre-wrap">{text(item.body)}</p>
        </article>
      ))}
    </section>
  ) : null;
}
export function UpdatesPage() {
  const [params, setParams] = useSearchParams();
  const kind = params.get("kind") || "";
  const page = Number(params.get("page")) || 1;
  const query = usePublicContent(kind, page);
  return (
    <section className="section container updates-page">
      <header className="page-hero">
        <div className="eyebrow">WHAT’S NEW IN MAYAFLOW</div>
        <h1>
          A clearer view of
          <br />
          what’s happening.
        </h1>
        <p>
          Announcements, product updates, and useful information published by
          the platform team.
        </p>
      </header>
      <div className="tabs">
        {[
          ["", "All updates"],
          ["announcement", "Announcements"],
          ["product_update", "Product updates"],
          ["faq", "FAQs"],
          ["support", "Support"],
        ].map(([key, title]) => (
          <button
            key={key}
            className={kind === key ? "active" : ""}
            onClick={() => setParams({ kind: key })}
          >
            {title}
          </button>
        ))}
      </div>
      {query.isPending ? (
        <Loading rows={4} />
      ) : query.error ? (
        <ErrorState error={query.error} retry={() => query.refetch()} />
      ) : listItems(query.data).length ? (
        <div className="public-update-list">
          {listItems(query.data).map((item) => (
            <article className="panel" key={item.id}>
              <div className="eyebrow">
                {label(item.kind)} · {date(item.created_at)}
              </div>
              <h2>{text(item.title)}</h2>
              <p className="pre-wrap">{text(item.body)}</p>
            </article>
          ))}
        </div>
      ) : (
        <Empty
          title="More to share soon."
          description="Published product updates and announcements will appear here."
          icon={<FileText size={26} />}
          action={
            <Link to="/product" className="text-link">
              Explore MayaFlow
              <ArrowUpRight size={15} />
            </Link>
          }
        />
      )}
      <Pagination
        page={page}
        total={query.data?.total || 0}
        pageSize={25}
        onChange={(next) => setParams({ kind, page: String(next) })}
      />
    </section>
  );
}
