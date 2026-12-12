import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Download, FileJson, Plus, Trash2, Upload, X } from "lucide-react";
import { api, type VerificationStatus } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

function statusVariant(status: VerificationStatus) {
  if (status === "VERIFIED") return "verified";
  if (status === "REJECTED") return "rejected";
  return "unverified";
}

export function ProfilePage() {
  const queryClient = useQueryClient();
  const { data, isLoading, error } = useQuery({
    queryKey: ["profile"],
    queryFn: api.getProfile,
  });

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [location, setLocation] = useState("");
  const [summary, setSummary] = useState("");
  const [github, setGithub] = useState("");
  const [linkedin, setLinkedin] = useState("");
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  // Quick-add form states
  const [skillName, setSkillName] = useState("");
  const [skillProf, setSkillProf] = useState("");
  const [eduInst, setEduInst] = useState("");
  const [eduDegree, setEduDegree] = useState("");
  const [eduField, setEduField] = useState("");
  const [expOrg, setExpOrg] = useState("");
  const [expRole, setExpRole] = useState("");
  const [expDesc, setExpDesc] = useState("");
  const [projName, setProjName] = useState("");
  const [projDesc, setProjDesc] = useState("");
  const [certName, setCertName] = useState("");
  const [certIssuer, setCertIssuer] = useState("");
  const [jsonInput, setJsonInput] = useState("");
  const [jsonConfirmVerified, setJsonConfirmVerified] = useState(false);
  const [jsonError, setJsonError] = useState<string | null>(null);
  const [jsonSuccess, setJsonSuccess] = useState<string | null>(null);

  useEffect(() => {
    if (data?.profile) {
      setFullName(data.profile.full_name);
      setEmail(data.profile.email);
      setPhone(data.profile.phone);
      setLocation(data.profile.location);
      setSummary(data.profile.professional_summary);
      setGithub(data.profile.links_json?.github ?? "");
      setLinkedin(data.profile.links_json?.linkedin ?? "");
    }
  }, [data]);

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ["profile"] });

  const saveProfileMutation = useMutation({
    mutationFn: () =>
      api.updateProfile({
        full_name: fullName,
        email,
        phone,
        location,
        professional_summary: summary,
        links_json: { github, linkedin },
      }),
    onSuccess: () => {
      invalidate();
      setSavedNotice("Profile saved.");
      setTimeout(() => setSavedNotice(null), 2500);
    },
  });

  const verifyMutation = useMutation({
    mutationFn: api.verifyEntity,
    onSuccess: invalidate,
  });

  const addSkillMutation = useMutation({
    mutationFn: () => api.addSkill({ name: skillName, proficiency: skillProf || null }),
    onSuccess: () => {
      setSkillName("");
      setSkillProf("");
      invalidate();
    },
  });

  const addEduMutation = useMutation({
    mutationFn: () =>
      api.addEducation({
        institution: eduInst,
        degree: eduDegree,
        field_of_study: eduField,
        start_date: "",
        end_date: "",
        graduation_date: "",
      }),
    onSuccess: () => {
      setEduInst("");
      setEduDegree("");
      setEduField("");
      invalidate();
    },
  });

  const addExpMutation = useMutation({
    mutationFn: () =>
      api.addExperience({
        organization: expOrg,
        role: expRole,
        employment_type: "",
        start_date: "",
        end_date: "",
        description: expDesc,
      }),
    onSuccess: () => {
      setExpOrg("");
      setExpRole("");
      setExpDesc("");
      invalidate();
    },
  });

  const addProjMutation = useMutation({
    mutationFn: () =>
      api.addProject({
        name: projName,
        description: projDesc,
        technologies: [],
        links: [],
      }),
    onSuccess: () => {
      setProjName("");
      setProjDesc("");
      invalidate();
    },
  });

  const addCertMutation = useMutation({
    mutationFn: () =>
      api.addCertification({
        name: certName,
        issuer: certIssuer,
        issue_date: "",
        expiry_date: "",
      }),
    onSuccess: () => {
      setCertName("");
      setCertIssuer("");
      invalidate();
    },
  });

  const importJsonMutation = useMutation({
    mutationFn: async () => {
      const parsed = JSON.parse(jsonInput) as Record<string, unknown>;
      return api.importJsonResume({ data: parsed, mark_verified: jsonConfirmVerified });
    },
    onSuccess: (res) => {
      setJsonError(null);
      setJsonInput("");
      setJsonSuccess(
        `Imported as ${res.verification_status}: ${res.skills_added} skills, ${res.experiences_added} experiences, ${res.education_added} education, ${res.projects_added} projects, ${res.certifications_added} certifications.`
      );
      invalidate();
    },
    onError: (err) => {
      setJsonSuccess(null);
      setJsonError(err instanceof Error ? err.message : "Invalid JSON resume.");
    },
  });

  function handleJsonFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    file.text().then((txt) => setJsonInput(txt));
    e.target.value = "";
  }

  async function handleExport() {
    const exported = await api.exportProfile();
    const blob = new Blob([JSON.stringify(exported, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "jobpilot-profile-export.json";
    a.click();
    URL.revokeObjectURL(url);
  }

  if (isLoading) {
    return <div className="text-sm text-[#5C4D44]">Loading candidate profile...</div>;
  }

  if (error || !data) {
    return (
      <div className="rounded-2xl border border-[#E6DDD3] bg-[#FCE8E7] p-4 text-sm text-[#2C1E16]">
        Failed to load profile.
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border border-[#E6DDD3] shadow-[0_12px_32px_rgba(44,30,22,0.05)] pb-5">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#2C1E16]">My Profile</h1>
          <p className="text-sm text-[#5C4D44] mt-1">
            Only verified facts are used as evidence for tailored resumes and answers.
          </p>
        </div>
        <Button variant="secondary" size="sm" onClick={handleExport}>
          <Download className="h-3.5 w-3.5" /> Export JSON
        </Button>
      </div>

      {/* JSON Resume Import */}
      <section className="rounded-[28px] border border-[#E6DDD3] shadow-[0_12px_32px_rgba(44,30,22,0.05)] bg-[#FFFFFF] p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-medium text-[#2C1E16] flex items-center gap-2">
              <FileJson className="h-4 w-4 text-[#2C1E16]" /> Import JSON Resume
            </h2>
            <p className="text-xs text-[#5C4D44] mt-0.5">
              Paste a standard JSON Resume (<code>basics</code>, <code>work</code>,{" "}
              <code>education</code>, <code>skills</code>, <code>projects</code>,{" "}
              <code>certificates</code>) or an exported JobPilot JSON file.
            </p>
          </div>
          <label className="inline-flex items-center gap-1.5 rounded-2xl border border-[#E6DDD3] bg-[#FAF7F2] px-3 h-8 text-xs text-[#2C1E16] hover:bg-[#F3ECE4] cursor-pointer">
            <Upload className="h-3.5 w-3.5" /> Load .json File
            <input type="file" accept=".json,application/json" className="hidden" onChange={handleJsonFile} />
          </label>
        </div>

        <textarea
          rows={5}
          placeholder='{"basics":{"name":"Alex Rivera","email":"alex@example.com"},"skills":[{"name":"Python"}],"work":[{"name":"Acme","position":"Engineer"}]}'
          value={jsonInput}
          onChange={(e) => setJsonInput(e.target.value)}
          className="w-full rounded-2xl border border-[#E6DDD3] bg-[#FAF7F2] p-3 text-xs font-mono text-[#2C1E16] placeholder:text-[#5C4D44] focus:border-[#2C1E16] focus:outline-none focus:ring-2 focus:ring-[#2C1E16]/15 focus:outline-none focus:ring-1 focus:ring-sky-500"
        />

        {jsonError && (
          <div role="alert" className="text-xs text-[#2C1E16]">
            {jsonError}
          </div>
        )}
        {jsonSuccess && <div className="text-xs text-[#2C1E16]">{jsonSuccess}</div>}

        <div className="flex flex-wrap items-center justify-between gap-3">
          <label className="flex items-center gap-2 text-xs text-[#5C4D44] cursor-pointer">
            <input
              type="checkbox"
              checked={jsonConfirmVerified}
              onChange={(e) => setJsonConfirmVerified(e.target.checked)}
              className="rounded border border-[#E6DDD3] bg-[#FAF7F2]"
            />
            I confirm these imported facts are accurate and verified (otherwise saved as UNVERIFIED)
          </label>

          <Button
            size="sm"
            disabled={!jsonInput.trim() || importJsonMutation.isPending}
            onClick={() => importJsonMutation.mutate()}
          >
            {importJsonMutation.isPending ? "Importing..." : "Import JSON Resume"}
          </Button>
        </div>
      </section>

      {/* Contact & Summary */}
      <section className="rounded-[28px] border border-[#E6DDD3] shadow-[0_12px_32px_rgba(44,30,22,0.05)] bg-[#FFFFFF] p-6 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-medium text-[#2C1E16]">Personal &amp; Contact Details</h2>
          {savedNotice && <span className="text-xs text-[#2C1E16]">{savedNotice}</span>}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-medium text-[#5C4D44] mb-1">Full name</label>
            <Input value={fullName} onChange={(e) => setFullName(e.target.value)} />
          </div>
          <div>
            <label className="block text-xs font-medium text-[#5C4D44] mb-1">Contact email</label>
            <Input value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
          <div>
            <label className="block text-xs font-medium text-[#5C4D44] mb-1">Phone</label>
            <Input value={phone} onChange={(e) => setPhone(e.target.value)} />
          </div>
          <div>
            <label className="block text-xs font-medium text-[#5C4D44] mb-1">Location</label>
            <Input value={location} onChange={(e) => setLocation(e.target.value)} />
          </div>
          <div>
            <label className="block text-xs font-medium text-[#5C4D44] mb-1">GitHub URL</label>
            <Input value={github} onChange={(e) => setGithub(e.target.value)} />
          </div>
          <div>
            <label className="block text-xs font-medium text-[#5C4D44] mb-1">LinkedIn URL</label>
            <Input value={linkedin} onChange={(e) => setLinkedin(e.target.value)} />
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium text-[#5C4D44] mb-1">
            Professional summary
          </label>
          <textarea
            rows={3}
            value={summary}
            onChange={(e) => setSummary(e.target.value)}
            className="w-full rounded-2xl border border-[#E6DDD3] bg-[#FAF7F2] p-3 text-sm text-[#2C1E16] placeholder:text-[#5C4D44] focus:border-[#2C1E16] focus:outline-none focus:ring-2 focus:ring-[#2C1E16]/15 focus:outline-none focus:ring-1 focus:ring-sky-500"
          />
        </div>

        <div className="flex justify-end">
          <Button
            onClick={() => saveProfileMutation.mutate()}
            disabled={saveProfileMutation.isPending}
          >
            {saveProfileMutation.isPending ? "Saving..." : "Save Details"}
          </Button>
        </div>
      </section>

      {/* Skills */}
      <section className="rounded-[28px] border border-[#E6DDD3] shadow-[0_12px_32px_rgba(44,30,22,0.05)] bg-[#FFFFFF] p-6 space-y-4">
        <h2 className="text-base font-medium text-[#2C1E16]">Skills</h2>
        <div className="flex flex-wrap gap-2">
          <Input
            placeholder="Skill (e.g. TypeScript)"
            value={skillName}
            onChange={(e) => setSkillName(e.target.value)}
            className="max-w-xs"
          />
          <Input
            placeholder="Proficiency (optional)"
            value={skillProf}
            onChange={(e) => setSkillProf(e.target.value)}
            className="max-w-xs"
          />
          <Button
            size="md"
            disabled={!skillName.trim() || addSkillMutation.isPending}
            onClick={() => addSkillMutation.mutate()}
          >
            <Plus className="h-4 w-4" /> Add Skill
          </Button>
        </div>

        <div className="divide-y divide-[#E6DDD3]">
          {data.skills.map((skill) => (
            <div key={skill.id} className="py-2.5 flex items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <span className="text-sm font-medium text-[#2C1E16]">{skill.name}</span>
                {skill.proficiency && (
                  <span className="text-xs text-[#5C4D44]">({skill.proficiency})</span>
                )}
                <Badge variant={statusVariant(skill.verification_status)}>
                  {skill.verification_status}
                </Badge>
              </div>
              <div className="flex items-center gap-1.5">
                <Button
                  size="sm"
                  variant="ghost"
                  title="Toggle verification"
                  onClick={() =>
                    verifyMutation.mutate({
                      entity_type: "skill",
                      entity_id: skill.id,
                      status:
                        skill.verification_status === "VERIFIED" ? "UNVERIFIED" : "VERIFIED",
                    })
                  }
                >
                  {skill.verification_status === "VERIFIED" ? (
                    <X className="h-3.5 w-3.5 text-[#2C1E16]" />
                  ) : (
                    <Check className="h-3.5 w-3.5 text-[#2C1E16]" />
                  )}
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => api.deleteSkill(skill.id).then(invalidate)}
                >
                  <Trash2 className="h-3.5 w-3.5 text-[#5C4D44] hover:text-[#2C1E16]" />
                </Button>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Experience */}
      <section className="rounded-[28px] border border-[#E6DDD3] shadow-[0_12px_32px_rgba(44,30,22,0.05)] bg-[#FFFFFF] p-6 space-y-4">
        <h2 className="text-base font-medium text-[#2C1E16]">Experience</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <Input
            placeholder="Organization"
            value={expOrg}
            onChange={(e) => setExpOrg(e.target.value)}
          />
          <Input placeholder="Role" value={expRole} onChange={(e) => setExpRole(e.target.value)} />
        </div>
        <Input
          placeholder="Description / achievements"
          value={expDesc}
          onChange={(e) => setExpDesc(e.target.value)}
        />
        <Button
          size="sm"
          disabled={!expOrg.trim() || !expRole.trim() || addExpMutation.isPending}
          onClick={() => addExpMutation.mutate()}
        >
          <Plus className="h-4 w-4" /> Add Experience
        </Button>

        <div className="divide-y divide-[#E6DDD3]">
          {data.experiences.map((exp) => (
            <div key={exp.id} className="py-3 flex items-start justify-between gap-4">
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-sm font-medium text-[#2C1E16]">
                    {exp.role} — {exp.organization}
                  </span>
                  <Badge variant={statusVariant(exp.verification_status)}>
                    {exp.verification_status}
                  </Badge>
                </div>
                {exp.description && (
                  <p className="text-xs text-[#5C4D44] mt-1">{exp.description}</p>
                )}
              </div>
              <Button
                size="sm"
                variant="ghost"
                onClick={() => api.deleteExperience(exp.id).then(invalidate)}
              >
                <Trash2 className="h-3.5 w-3.5 text-[#5C4D44] hover:text-[#2C1E16]" />
              </Button>
            </div>
          ))}
        </div>
      </section>

      {/* Education */}
      <section className="rounded-[28px] border border-[#E6DDD3] shadow-[0_12px_32px_rgba(44,30,22,0.05)] bg-[#FFFFFF] p-6 space-y-4">
        <h2 className="text-base font-medium text-[#2C1E16]">Education</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <Input
            placeholder="Institution"
            value={eduInst}
            onChange={(e) => setEduInst(e.target.value)}
          />
          <Input
            placeholder="Degree"
            value={eduDegree}
            onChange={(e) => setEduDegree(e.target.value)}
          />
          <Input
            placeholder="Field of study"
            value={eduField}
            onChange={(e) => setEduField(e.target.value)}
          />
        </div>
        <Button
          size="sm"
          disabled={!eduInst.trim() || addEduMutation.isPending}
          onClick={() => addEduMutation.mutate()}
        >
          <Plus className="h-4 w-4" /> Add Education
        </Button>

        <div className="divide-y divide-[#E6DDD3]">
          {data.education.map((edu) => (
            <div key={edu.id} className="py-2.5 flex items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <span className="text-sm font-medium text-[#2C1E16]">{edu.institution}</span>
                <span className="text-xs text-[#5C4D44]">
                  {edu.degree} {edu.field_of_study}
                </span>
                <Badge variant={statusVariant(edu.verification_status)}>
                  {edu.verification_status}
                </Badge>
              </div>
              <Button
                size="sm"
                variant="ghost"
                onClick={() => api.deleteEducation(edu.id).then(invalidate)}
              >
                <Trash2 className="h-3.5 w-3.5 text-[#5C4D44] hover:text-[#2C1E16]" />
              </Button>
            </div>
          ))}
        </div>
      </section>

      {/* Projects & Certifications */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <section className="rounded-[28px] border border-[#E6DDD3] shadow-[0_12px_32px_rgba(44,30,22,0.05)] bg-[#FFFFFF] p-6 space-y-4">
          <h2 className="text-base font-medium text-[#2C1E16]">Projects</h2>
          <Input
            placeholder="Project name"
            value={projName}
            onChange={(e) => setProjName(e.target.value)}
          />
          <Input
            placeholder="Description"
            value={projDesc}
            onChange={(e) => setProjDesc(e.target.value)}
          />
          <Button
            size="sm"
            disabled={!projName.trim() || addProjMutation.isPending}
            onClick={() => addProjMutation.mutate()}
          >
            <Plus className="h-4 w-4" /> Add Project
          </Button>
          <div className="divide-y divide-[#E6DDD3]">
            {data.projects.map((p) => (
              <div key={p.id} className="py-2.5 flex items-center justify-between">
                <div>
                  <div className="text-sm font-medium text-[#2C1E16]">{p.name}</div>
                  {p.description && <div className="text-xs text-[#5C4D44]">{p.description}</div>}
                </div>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => api.deleteProject(p.id).then(invalidate)}
                >
                  <Trash2 className="h-3.5 w-3.5 text-[#5C4D44] hover:text-[#2C1E16]" />
                </Button>
              </div>
            ))}
          </div>
        </section>

        <section className="rounded-[28px] border border-[#E6DDD3] shadow-[0_12px_32px_rgba(44,30,22,0.05)] bg-[#FFFFFF] p-6 space-y-4">
          <h2 className="text-base font-medium text-[#2C1E16]">Certifications</h2>
          <Input
            placeholder="Certification name"
            value={certName}
            onChange={(e) => setCertName(e.target.value)}
          />
          <Input
            placeholder="Issuer"
            value={certIssuer}
            onChange={(e) => setCertIssuer(e.target.value)}
          />
          <Button
            size="sm"
            disabled={!certName.trim() || addCertMutation.isPending}
            onClick={() => addCertMutation.mutate()}
          >
            <Plus className="h-4 w-4" /> Add Certification
          </Button>
          <div className="divide-y divide-[#E6DDD3]">
            {data.certifications.map((c) => (
              <div key={c.id} className="py-2.5 flex items-center justify-between">
                <div>
                  <div className="text-sm font-medium text-[#2C1E16]">{c.name}</div>
                  {c.issuer && <div className="text-xs text-[#5C4D44]">{c.issuer}</div>}
                </div>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => api.deleteCertification(c.id).then(invalidate)}
                >
                  <Trash2 className="h-3.5 w-3.5 text-[#5C4D44] hover:text-[#2C1E16]" />
                </Button>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
