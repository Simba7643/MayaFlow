import { createContext, useContext, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, post } from "../lib/api";
import type { AuthResponse, Membership } from "../lib/types";
interface AuthContextType {
  data: AuthResponse | undefined;
  loading: boolean;
  refresh: () => Promise<void>;
  login: (email: string, password: string) => Promise<AuthResponse>;
  logout: () => Promise<void>;
  orgId: string;
  setOrgId: (id: string) => void;
  membership: Membership | undefined;
  can: (permission: string) => boolean;
}
const AuthContext = createContext<AuthContextType | undefined>(undefined);
export function AuthProvider({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const auth = useQuery({
    queryKey: ["auth"],
    queryFn: () => api<AuthResponse>("/auth/me"),
    retry: false,
    staleTime: 120000,
  });
  const [chosen, setChosen] = useState(
    () => sessionStorage.getItem("mayaflow_org") || "",
  );
  const internal =
    auth.data?.memberships.filter(
      (m) => !["customer", "agent"].includes(m.role),
    ) || [];
  const orgId = internal.some((m) => m.organization_id === chosen)
    ? chosen
    : internal[0]?.organization_id || "";
  const membership = internal.find((m) => m.organization_id === orgId);
  const value = useMemo<AuthContextType>(
    () => ({
      data: auth.data,
      loading: auth.isPending,
      orgId,
      membership,
      setOrgId(id) {
        setChosen(id);
        sessionStorage.setItem("mayaflow_org", id);
      },
      async refresh() {
        await auth.refetch();
      },
      async login(email, password) {
        const data = await post<AuthResponse>("/auth/login", {
          email,
          password,
        });
        client.setQueryData(["auth"], data);
        return data;
      },
      async logout() {
        await post("/auth/logout", {});
        client.clear();
        client.setQueryData(["auth"], null);
        sessionStorage.removeItem("mayaflow_org");
        setChosen("");
      },
      can(permission) {
        return (
          !!membership &&
          (["owner", "admin"].includes(membership.role) ||
            membership.permissions?.includes("*") ||
            membership.permissions?.includes(permission))
        );
      },
    }),
    [auth.data, auth.isPending, orgId, membership, client],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
export const useAuth = () => {
  const value = useContext(AuthContext);
  if (!value) throw new Error("AuthProvider missing");
  return value;
};
