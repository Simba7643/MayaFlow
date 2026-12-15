# MayaFlow identity and interface guide

## Identity

**MayaFlow — Business Operations Cloud**

**Everything Your Business Needs. One Connected Workspace.**

The visual direction uses an open geometric M with connected teal and sky-blue strokes. The user-supplied reference informed the dark navy palette and geometric direction. The delivered symbol and wordmark images were generated for MayaFlow; the reference's `CREATIVE` wordmark is not used in the product.

The shared `Brand` component uses the symbol and real interface text, keeping the product name sharp at navigation sizes. The symbol is displayed through an SVG viewport, while the wordmark remains selectable text. Alternate image wordmarks are supplied for use outside the application.

## Asset map

| Asset | Path | Intended use |
| --- | --- | --- |
| Primary wordmark | `frontend/public/brand/mayaflow-logo-primary.png` | General light-background documents and product material |
| Light-background wordmark | `frontend/public/brand/mayaflow-logo-light.png` | Light surfaces |
| Dark-background wordmark | `frontend/public/brand/mayaflow-logo-dark.png` | Navy presentation surfaces |
| Standalone symbol | `frontend/public/brand/mayaflow-symbol.png` | Shared application mark and icon applications |
| Favicon | `frontend/public/favicon.png` | Browser icon used by `index.html` |
| Shared navigation brand | `frontend/src/components/UI.tsx` | Consistent application wordmark and symbol |

The primary/light PNGs intentionally share the same approved wordmark. The dark PNG includes its navy background. The generated symbol has transparent surrounding space. A small legacy vector favicon is retained in the asset folder as an optional source alternative; the application uses the generated PNG favicon.

## Design direction used for the generated artwork

The artwork brief was to create a minimal abstract M representing connected operations and forward movement, with an uncluttered silhouette, teal-to-blue color movement, and no brain imagery or decorative orbit circles. Wordmark variants use the exact MayaFlow name and the Business Operations Cloud descriptor. Light and dark assets were reviewed separately; the selected dark artwork uses a solid navy surface for clean edges.

This describes the artwork direction and the chosen outputs. The runtime interface uses explicit layout, type and color rules in source rather than depending on image-generated text for navigation or controls.

## Color and typography

| Token | Value | Role |
| --- | --- | --- |
| Navy | `#082630` | Brand foundation and dark surfaces |
| Teal | `#009B83` | Primary actions and links |
| Bright teal | `#00C5A3` | Accent and identity |
| Sky | `#35A8E8` | Secondary charts and highlights |
| Text | `#18323C` | Primary light-theme text |
| Muted | `#6D7C85` | Supporting information |
| Canvas | `#F5F7FA` | Workspace background |
| Panel | `#FFFFFF` | Light-theme cards and forms |
| Border | `#E4EAEE` | Separation and input outlines |

Inter is self-hosted through `@fontsource/inter`. No third-party font service is required at runtime. Font and Lucide icon notices are included in `frontend/public/licenses/` and copied into the frontend production build.

## Interface behavior

Marketing pages explain the connected product with a clearly illustrative product preview. Authenticated dashboards obtain their business values from the API. Seeded organizations display the Demo Workspace label. Light/dark workspace themes change semantic surface and text tokens; they do not alter business data.

Shared components implement form validation, focused dialogs, keyboard Escape, confirmation for archive/delete/issue actions, loading skeletons, empty states and error feedback. Project and task status changes work through both board interaction and explicit select controls. Tables keep wide content inside their own horizontal scroller on small screens, with actions accessible at the edge.

The interface honors reduced-motion preferences. Primary navigation, related-record selectors and icon-only actions have accessible names. The executed component and browser coverage is recorded in [VERIFICATION.md](VERIFICATION.md); these checks are not a claim of a comprehensive accessibility certification.

## Localization scope

The delivered product is English-first. Navigation, resource form definitions, product descriptions, solution descriptions and FAQs have locale resources. `am.ts` supplies initial Amharic keys and a starting structure. Full translated transactional interfaces and Amharic PDF typography remain separate localization work. Number/currency and timestamp formatting follow organization settings; date-only deadlines preserve their calendar date.
