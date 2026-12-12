import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ShieldCheck } from "lucide-react";
import { api } from "@/api/client";
import { useAuthStore } from "@/store/authStore";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export function LoginPage() {
  const navigate = useNavigate();
  const setSession = useAuthStore((s) => s.setSession);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await api.login({ email, password });
      setSession(res.access_token, res.refresh_token, res.user);
      navigate("/overview");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to sign in.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#FBF9F6] px-4 py-8">
      <div className="w-full max-w-md rounded-[28px] border border-[#E6DDD3] bg-[#FFFFFF] p-8 shadow-[0_12px_32px_rgba(44,30,22,0.05)]">
        <div className="flex items-center gap-3 mb-7">
          <div className="h-10 w-10 rounded-full bg-[#2C1E16] flex items-center justify-center text-[#FBF9F6]">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-extrabold text-[#2C1E16]">AI JobPilot</h1>
            <p className="text-xs italic text-[#5C4D44]">Fact-grounded application copilot</p>
          </div>
        </div>

        <h2 className="text-2xl font-bold text-[#2C1E16] mb-1.5">Sign in</h2>
        <p className="text-sm text-[#5C4D44] mb-6">
          Access your verified candidate profile and job workspace.
        </p>

        {error && (
          <div
            role="alert"
            className="mb-4 rounded-2xl border border-[#E7B5B3] bg-[#FCE8E7] px-4 py-2.5 text-sm font-medium text-[#9E2A27]"
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="email" className="block text-xs font-semibold text-[#2C1E16] mb-1.5">
              Email
            </label>
            <Input
              id="email"
              type="email"
              required
              autoComplete="email"
              placeholder="you@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="password" className="block text-xs font-semibold text-[#2C1E16] mb-1.5">
              Password
            </label>
            <Input
              id="password"
              type="password"
              required
              autoComplete="current-password"
              placeholder="••••••••"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          <Button type="submit" className="w-full" disabled={loading}>
            {loading ? "Signing in…" : "Sign in"}
          </Button>
        </form>

        <p className="mt-6 text-center text-xs text-[#5C4D44]">
          Don&apos;t have an account?{" "}
          <Link to="/register" className="font-semibold text-[#2C1E16] underline decoration-[#D9534F] decoration-2 underline-offset-4 hover:text-[#9E2A27]">
            Create one
          </Link>
        </p>
      </div>
    </div>
  );
}
