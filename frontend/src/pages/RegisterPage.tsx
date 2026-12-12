import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ShieldCheck } from "lucide-react";
import { api } from "@/api/client";
import { useAuthStore } from "@/store/authStore";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export function RegisterPage() {
  const navigate = useNavigate();
  const setSession = useAuthStore((s) => s.setSession);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await api.register({ full_name: fullName, email, password });
      setSession(res.access_token, res.refresh_token, res.user);
      navigate("/profile");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to create account.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#FFFBEB] px-4 py-8">
      <div className="w-full max-w-md border-4 border-[#000000] bg-[#FFFFFF] p-8 shadow-[8px_8px_0_#000000]">
        <div className="flex items-center gap-3 mb-6">
          <div className="h-11 w-11 border-[3px] border-[#000000] bg-[#FFEB3B] shadow-[4px_4px_0_#000000] flex items-center justify-center text-[#000000]">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-[#000000]">AI JobPilot</h1>
            <p className="text-xs font-bold text-[#000000]">
              <span className="highlight">Fact-grounded application copilot</span>
            </p>
          </div>
        </div>

        <h2 className="text-2xl font-bold text-[#000000] mb-1">Create account</h2>
        <p className="text-sm text-[#1F1F1F] mb-6">
          Start building your verified candidate profile.
        </p>

        {error && (
          <div
            role="alert"
            className="mb-4 border-[3px] border-[#000000] bg-[#FF5252] px-3 py-2 text-sm font-bold text-[#000000] shadow-[4px_4px_0_#000000]"
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="fullName" className="block text-xs font-bold text-[#000000] mb-1.5">
              Full name
            </label>
            <Input
              id="fullName"
              type="text"
              required
              placeholder="Alex Rivera"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="email" className="block text-xs font-bold text-[#000000] mb-1.5">
              Email
            </label>
            <Input
              id="email"
              type="email"
              required
              autoComplete="email"
              placeholder="alex@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="password" className="block text-xs font-bold text-[#000000] mb-1.5">
              Password (min 8 characters)
            </label>
            <Input
              id="password"
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              placeholder="••••••••"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          <Button type="submit" className="w-full" disabled={loading}>
            {loading ? "Creating account…" : "Create account"}
          </Button>
        </form>

        <p className="mt-6 text-center text-xs font-bold text-[#000000]">
          Already have an account?{" "}
          <Link
            to="/login"
            className="bg-[#2196F3] px-1.5 py-0.5 border-2 border-[#000000] text-[#000000] hover:bg-[#FFEB3B]"
          >
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
