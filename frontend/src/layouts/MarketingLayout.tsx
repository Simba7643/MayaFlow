import { useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { ArrowRight, ChevronDown, Menu, X } from "lucide-react";
import { Brand } from "../components/UI";
import { Announcement } from "../components/PublicContent";
const menus = {
  Product: [
    ["Connected workspace", "/product"],
    ["Customers & relationships", "/product/crm"],
    ["Projects & tasks", "/product/projects"],
    ["Services & finance", "/product/services"],
    ["Maya AI assistant", "/product/ai"],
  ],
  Solutions: [
    ["IT & software companies", "/solutions/it-companies"],
    ["Digital agencies", "/solutions/digital-agencies"],
    ["Maintenance & repair", "/solutions/maintenance"],
    ["Consulting businesses", "/solutions/consulting"],
    ["Professional services", "/solutions/professional-services"],
    ["Property services", "/solutions/property-services"],
    ["Independent professionals", "/solutions/independent-professionals"],
  ],
  Resources: [
    ["Product updates", "/updates"],
    ["About MayaFlow", "/about"],
    ["Product guide", "/product"],
    ["Help & contact", "/contact"],
    ["Frequently asked questions", "/pricing#faq"],
  ],
};
export function MarketingLayout() {
  const [mobile, setMobile] = useState(false);
  const [menu, setMenu] = useState<string | null>(null);
  const location = useLocation();
  return (
    <div className="marketing">
      <Announcement />
      <header className="marketing-header">
        <div className="marketing-nav container">
          <Brand />
          <nav
            aria-label="Main navigation"
            className={mobile ? "nav-open" : ""}
          >
            {Object.entries(menus).map(([name, items]) => (
              <div className="nav-dropdown" key={name}>
                <button
                  className={menu === name ? "open" : ""}
                  onClick={() => setMenu(menu === name ? null : name)}
                  aria-expanded={menu === name}
                >
                  {name}
                  <ChevronDown size={14} />
                </button>
                {menu === name && (
                  <div className="nav-dropdown-panel">
                    {items.map(([title, to]) => (
                      <Link
                        key={to}
                        to={to}
                        onClick={() => {
                          setMenu(null);
                          setMobile(false);
                        }}
                      >
                        {title}
                        <ArrowRight size={14} />
                      </Link>
                    ))}
                  </div>
                )}
              </div>
            ))}
            <NavLink to="/pricing" onClick={() => setMobile(false)}>
              Pricing
            </NavLink>
          </nav>
          <div className="nav-actions">
            <Link to="/login" className="login-link">
              Log in
            </Link>
            <Link to="/register" className="button button-primary">
              Get started
              <ArrowRight size={15} />
            </Link>
            <button
              className="icon-button mobile-toggle"
              aria-label={mobile ? "Close menu" : "Open menu"}
              onClick={() => setMobile(!mobile)}
            >
              {mobile ? <X /> : <Menu />}
            </button>
          </div>
        </div>
      </header>
      <main key={location.pathname}>
        <Outlet />
      </main>
      <footer className="marketing-footer">
        <div className="container footer-grid">
          <div className="footer-brand">
            <Brand light />
            <p>
              Everything your business needs.
              <br />
              One connected workspace.
            </p>
            <span className="footer-note">
              Built for the way service businesses work.
            </span>
          </div>
          <div>
            <h4>Product</h4>
            <Link to="/product/crm">Customer management</Link>
            <Link to="/product/projects">Projects & tasks</Link>
            <Link to="/product/services">Service operations</Link>
            <Link to="/product/finance">Business finance</Link>
            <Link to="/product/ai">Maya AI</Link>
          </div>
          <div>
            <h4>Explore</h4>
            <Link to="/solutions/it-companies">For IT companies</Link>
            <Link to="/solutions/digital-agencies">For agencies</Link>
            <Link to="/solutions/consulting">For consultants</Link>
            <Link to="/pricing">Plans & pricing</Link>
          </div>
          <div>
            <h4>Company</h4>
            <Link to="/about">About MayaFlow</Link>
            <Link to="/updates">Product updates</Link>
            <Link to="/contact">Contact & support</Link>
            <Link to="/privacy">Privacy</Link>
            <Link to="/terms">Terms of service</Link>
          </div>
        </div>
        <div className="container footer-bottom">
          <span>
            © {new Date().getFullYear()} MayaFlow. All rights reserved.
          </span>
          <span>Organized work. Confident growth.</span>
        </div>
      </footer>
    </div>
  );
}
