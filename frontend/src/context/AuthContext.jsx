import { createContext, useCallback, useContext, useEffect, useState } from "react";
import {
  apiClient,
  getAccessToken,
  registerLogoutHandler,
  setAccessToken,
  unwrapData,
} from "../api/client";

const AuthContext = createContext(null);

export function defaultRouteForRole(role) {
  switch (role) {
    case "SUPER_ADMIN":
      return "/admin/dashboard";
    case "PG_OWNER":
      return "/owner/dashboard";
    case "TENANT":
      return "/tenant/dashboard";
    default:
      return "/login";
  }
}

export function AuthProvider({ children, skipBootstrap = false }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(!skipBootstrap);

  const clearAuth = useCallback(() => {
    setAccessToken(null);
    setUser(null);
  }, []);

  useEffect(() => {
    registerLogoutHandler(clearAuth);
  }, [clearAuth]);

  const bootstrap = useCallback(async () => {
    setLoading(true);
    try {
      let token = getAccessToken();
      if (!token) {
        const sessionRes = await apiClient.get("/auth/session");
        const sessionData = unwrapData(sessionRes);
        if (!sessionData?.has_session) {
          setUser(null);
          return null;
        }
        const refreshRes = await apiClient.post("/auth/refresh", {});
        const data = unwrapData(refreshRes);
        token = data?.access_token;
        if (token) {
          setAccessToken(token);
        }
        if (data?.user) {
          setUser(data.user);
          return data.user;
        }
      }
      if (token) {
        const meRes = await apiClient.get("/auth/me");
        const me = unwrapData(meRes);
        setUser(me);
        return me;
      }
      setUser(null);
      return null;
    } catch {
      clearAuth();
      return null;
    } finally {
      setLoading(false);
    }
  }, [clearAuth]);

  useEffect(() => {
    if (!skipBootstrap) {
      bootstrap();
    }
  }, [skipBootstrap, bootstrap]);

  const login = useCallback(async ({ email, password }) => {
    const res = await apiClient.post("/auth/login", { email, password });
    const data = unwrapData(res);
    setAccessToken(data.access_token);
    setUser(data.user);
    return data.user;
  }, []);

  const registerOwner = useCallback(async (payload) => {
    const res = await apiClient.post("/auth/register", payload);
    return unwrapData(res);
  }, []);

  const registerTenant = useCallback(async (payload) => {
    const res = await apiClient.post("/auth/register-tenant", payload);
    const data = unwrapData(res);
    setAccessToken(data.access_token);
    setUser(data.user);
    return data.user;
  }, []);

  const activateTenant = useCallback(async (payload) => {
    const res = await apiClient.post("/auth/tenant/activate", payload);
    const data = unwrapData(res);
    setAccessToken(data.access_token);
    setUser(data.user);
    return data.user;
  }, []);

  const refreshUser = useCallback(async () => {
    const meRes = await apiClient.get("/auth/me");
    const me = unwrapData(meRes);
    setUser(me);
    return me;
  }, []);

  const logout = useCallback(async () => {
    try {
      await apiClient.post("/auth/logout", {});
    } catch {
      // Ignore network/401 errors during logout cleanup
    } finally {
      clearAuth();
    }
  }, [clearAuth]);

  return (
    <AuthContext.Provider
      value={{
        user,
        role: user?.role || null,
        loading,
        isAuthenticated: Boolean(user),
        login,
        registerOwner,
        registerTenant,
        activateTenant,
        refreshUser,
        logout,
        bootstrap,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return ctx;
}
