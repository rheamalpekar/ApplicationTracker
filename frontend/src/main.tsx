import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

type Values = Record<string, string | string[] | null>;

type Evidence = {
  value: string | string[] | null;
  is_grounded: boolean;
  confidence_label: string;
  evidence_quote: string;
};

type Draft = {
  id: string;
  values: Values;
  fields: Record<string, Evidence>;
  health_score: number;
};

type RecordRow = {
  id: string;
  company: string;
  role: string;
  status: string;
  location: string;
  revision: number;
  requirements: string;
  notes: string;
};

const statuses = [
  'Saved',
  'Applied',
  'Interviewing',
  'Offer',
  'Rejected',
  'Withdrawn',
];

async function api(path: string, method = 'GET', body?: unknown) {
  const response = await fetch('/api' + path, {
    method,
    headers: {
      'Content-Type': 'application/json',
      'X-Ledger-Request': '1',
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });

  const data = await response.json();
  if (!response.ok) {
    throw new Error(
      typeof data.detail === 'string'
        ? data.detail
        : 'Please check your entries.',
    );
  }
  return data;
}

function App() {
  const [signed, setSigned] = useState(false);
  const [register, setRegister] = useState(false);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [rows, setRows] = useState<RecordRow[]>([]);
  const [text, setText] = useState('');

  const [draft, setDraft] = useState<Draft | null>(null);
  const [values, setValues] = useState<Values>({});
  const [query, setQuery] = useState('');
  const [stage, setStage] = useState('');
  const [editing, setEditing] = useState<RecordRow | null>(null);

  const [resume, setResume] = useState('');
  const [gap, setGap] = useState<unknown>(null);
  const [insights, setInsights] = useState<unknown>(null);
  const [allow, setAllow] = useState(false);

  const load = async () => {
    setRows(await api('/applications'));
    setSigned(true);
  };

  useEffect(() => {
    load().catch(() => undefined);
  }, []);

  async function perform(fn: () => Promise<void>) {
    setBusy(true);
    setError('');
    try {
      await fn();
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function accept(nextDraft: Draft) {
    setEditing(null);
    setDraft(nextDraft);
    setValues({ ...nextDraft.values, status: 'Saved', notes: '' });
    setAllow(false);
    setGap(null);
    api('/drafts/' + nextDraft.id + '/events', 'POST', {
      event: 'review_open',
    }).catch(() => undefined);
  }

  async function abandon() {
    if (draft?.id && !editing) {
      await api('/drafts/' + draft.id + '/events', 'POST', {
        event: 'abandon',
      });
    }
    setDraft(null);
    setEditing(null);
  }

  if (!signed) {
    return (
      <main className="auth">
        <section className="story">
          <a className="brand" href="/">▦ application ledger</a>
          <span className="eyebrow">YOUR CAREER, ON YOUR TERMS</span>
          <h1>
            Big ambitions.
            <br />
            A clearer
            <br />
            <em>next step.</em>
          </h1>
          <p>
            From your first internship to your next offer. Keep opportunities,
            details, and decisions in one place.
          </p>
          <div className="preview">
            <span>YOUR NEXT CHAPTER</span>
            <h3>Software Engineer Intern</h3>
            <p>New York, NY · Summer opportunity</p>
            <b className="pill">Interviewing</b>
            <small>Illustrative application</small>
          </div>
        </section>

        <section className="entry">
          <span className="eyebrow">BUILT FOR STUDENTS & EARLY CAREERS</span>
          <h2>{register ? 'Start your next chapter.' : 'Welcome back.'}</h2>
          <p>
            {register
              ? 'Make room for the opportunities ahead.'
              : 'Your opportunities are right where you left them.'}
          </p>

          <form
            onSubmit={(event) => {
              event.preventDefault();
              void perform(async () => {
                if (register) {
                  await api('/register', 'POST', { email, password });
                }
                await api('/login', 'POST', { email, password });
                await load();
              });
            }}
          >
            <label>
              Email
              <input
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
            </label>

            <label>
              Password
              <input
                type="password"
                required
                minLength={12}
                maxLength={128}
                autoComplete={register ? 'new-password' : 'current-password'}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
            </label>

            <small>
              Use at least 12 characters. Password recovery is not yet available.
            </small>
            <button disabled={busy}>
              {busy
                ? 'One moment…'
                : register
                  ? 'Create your workspace'
                  : 'Sign in →'}
            </button>
          </form>

          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          <button className="link" onClick={() => setRegister(!register)}>
            {register
              ? 'Already have an account? Sign in'
              : 'New here? Create an account'}
          </button>
          <p className="privacy">Your workspace is private to your account.</p>
        </section>
      </main>
    );
  }

  const filteredRows = rows.filter((row) => {
    const matchesStage = !stage || row.status === stage;
    const searchText = (row.company + ' ' + row.role).toLowerCase();
    const matchesQuery = searchText.includes(query.toLowerCase());
    return matchesStage && matchesQuery;
  });

  return (
    <>
      <header>
        <a href="/" className="brand">▦ application ledger</a>
        <button
          className="secondary"
          disabled={busy}
          onClick={() =>
            void perform(async () => {
              await abandon();
              await api('/logout', 'POST');
              setSigned(false);
            })
          }
        >
          Sign out
        </button>
      </header>

      <main className="workspace">
        <span className="eyebrow">YOUR CAREER WORKSPACE</span>
        <h1>Make your next move.</h1>
        <p className="subtitle">A little less admin. A little more momentum.</p>

        <div className="metrics">
          <div>
            <strong>{rows.length}</strong>
            <span>Opportunities</span>
          </div>
          <div>
            <strong>
              {rows.filter((row) => row.status === 'Interviewing').length}
            </strong>
            <span>In conversation</span>
          </div>
          <div>
            <strong>{rows.filter((row) => row.status === 'Offer').length}</strong>
            <span>Offers</span>
          </div>
        </div>

        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}

        <div className="columns">
          <section className="panel">
            <span className="eyebrow">01 / DISCOVER & REVIEW</span>
            <h2>Add an opportunity</h2>

            <label>
              Job posting or full copied webpage
              <textarea
                rows={8}
                maxLength={500000}
                value={text}
                onChange={(event) => setText(event.target.value)}
                placeholder="Paste the full job page here, including the job description and surrounding page text…"
              />
            </label>
            <small>
              You can paste the entire page. The extractor focuses on the main
              vacancy and ignores menus, footers, cookie notices, ads, and
              recommended-job snippets.
            </small>
            <small>{text.length.toLocaleString()} / 500,000 characters</small>
            <small>
              Extraction sends this text to Google. Remove personal or sensitive
              information first.
            </small>

            <button
              disabled={busy || !text.trim()}
              onClick={() =>
                void perform(async () => {
                  await abandon();
                  const result = await api('/extract', 'POST', {
                    raw_text: text,
                  });
                  accept(result as Draft);
                })
              }
            >
              {busy ? 'Working…' : 'Extract details →'}
            </button>

            <button
              className="secondary"
              disabled={busy}
              onClick={() =>
                void perform(async () => {
                  await abandon();
                  setValues({
                    company: '',
                    role: '',
                    location: '',
                    deadline: '',
                    pay: '',
                    url: '',
                    requirements: '',
                    notes: '',
                    status: 'Saved',
                  });
                  setDraft({
                    id: '',
                    fields: {},
                    values: {},
                    health_score: 0,
                  });
                })
              }
            >
              Enter manually
            </button>

            <details>
              <summary>Resume gap analysis & guided agent</summary>
              <label>
                Resume text
                <textarea
                  rows={4}
                  value={resume}
                  maxLength={60000}
                  onChange={(event) => setResume(event.target.value)}
                />
              </label>
              <label>
                Or upload a plain-text resume
                <input
                  type="file"
                  accept=".txt"
                  onChange={async (event) => {
                    const file = event.target.files?.[0];
                    if (file) {
                      if (file.size > 60000) {
                        setError('Resume must be under 60 KB');
                        return;
                      }
                      setResume(await file.text());
                    }
                  }}
                />
              </label>
              <small>
                The agent extracts, checks evidence, and compares keywords.
                Saving always requires your review.
              </small>
              <button
                disabled={busy || !resume || !text}
                onClick={() =>
                  void perform(async () => {
                    await abandon();
                    const result = await api('/agent', 'POST', {
                      raw_text: text,
                      resume,
                    });
                    if (result.draft) {
                      accept(result.draft as Draft);
                    }
                    setGap(result.gap || result);
                  })
                }
              >
                Run guided analysis
              </button>
            </details>

            {draft && (
              <div className="review">
                <h2>Review before saving</h2>
                <p>
                  Check highlighted fields against the quote. An unknown value
                  is left blank.
                </p>

                {Object.entries(values).map(([key, value]) => {
                  const fieldKey =
                    key === 'role'
                      ? 'role_title'
                      : key === 'requirements'
                        ? 'qualifications'
                        : key;
                  const field = draft.fields[fieldKey];
                  const warn =
                    field &&
                    (!field.is_grounded || field.confidence_label === 'LOW');

                  return (
                    <label
                      key={key}
                      className={warn ? 'uncertain' : undefined}
                    >
                      {key.replaceAll('_', ' ')}{' '}
                      {warn && <b className="badge">Check source</b>}

                      {key === 'status' ? (
                        <select
                          value={String(value)}
                          onChange={(event) =>
                            setValues({ ...values, [key]: event.target.value })
                          }
                        >
                          {statuses.map((status) => (
                            <option key={status}>{status}</option>
                          ))}
                        </select>
                      ) : (
                        <textarea
                          rows={key === 'requirements' ? 4 : 1}
                          value={
                            Array.isArray(value)
                              ? value.join('\n')
                              : value || ''
                          }
                          onChange={(event) =>
                            setValues({
                              ...values,
                              [key]:
                                key === 'tech_stack'
                                  ? event.target.value
                                      .split('\n')
                                      .filter(Boolean)
                                  : event.target.value,
                            })
                          }
                        />
                      )}

                      {field && (
                        <small>
                          Evidence: {field.evidence_quote || 'Not stated in source'}
                        </small>
                      )}
                    </label>
                  );
                })}

                <label className="check">
                  <input
                    type="checkbox"
                    checked={allow}
                    onChange={(event) => setAllow(event.target.checked)}
                  />
                  Allow a duplicate after checking existing applications
                </label>

                <div className="actions">
                  <button
                    disabled={busy}
                    onClick={() =>
                      void perform(async () => {
                        if (editing) {
                          await api('/applications/' + editing.id, 'PUT', {
                            values,
                            revision: editing.revision,
                            allow_duplicate: allow,
                          });
                        } else if (draft.id) {
                          await api('/drafts/' + draft.id + '/save', 'POST', {
                            values,
                            allow_duplicate: allow,
                          });
                        } else {
                          await api('/applications', 'POST', {
                            values,
                            allow_duplicate: allow,
                          });
                        }
                        setDraft(null);
                        setEditing(null);
                        await load();
                      })
                    }
                  >
                    Save application
                  </button>

                  <button
                    disabled={busy || !draft.id || !!editing}
                    className="secondary"
                    onClick={() =>
                      void perform(async () => {
                        const regenerated = await api(
                          '/drafts/' + draft.id + '/regenerate',
                          'POST',
                        );
                        accept(regenerated as Draft);
                      })
                    }
                  >
                    Regenerate
                  </button>

                  <button
                    disabled={busy}
                    className="link"
                    onClick={() => void perform(abandon)}
                  >
                    Discard
                  </button>
                </div>

                <button
                  disabled={busy || !resume || !draft.id || !!editing}
                  className="secondary"
                  onClick={() =>
                    void perform(async () => {
                      setGap(
                        await api('/drafts/' + draft.id + '/gap', 'POST', {
                          resume,
                        }),
                      );
                    })
                  }
                >
                  Compare resume
                </button>
              </div>
            )}

            {gap !== null && (
              <details open>
                <summary>Resume analysis</summary>
                <pre>{JSON.stringify(gap, null, 2)}</pre>
              </details>
            )}
          </section>

          <section>
            <div className="section-head">
              <h2>Saved applications</h2>
              <span>
                {rows.length} total · <a href="/api/export">Export CSV</a>
              </span>
            </div>

            <div className="filters">
              <input
                aria-label="Search applications"
                placeholder="Search company or role"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
              <select
                aria-label="Filter status"
                value={stage}
                onChange={(event) => setStage(event.target.value)}
              >
                <option value="">All stages</option>
                {statuses.map((status) => (
                  <option key={status}>{status}</option>
                ))}
              </select>
            </div>

            {filteredRows.map((row) => (
              <article
                key={row.id}
                className={'job ' + row.status.toLowerCase()}
              >
                <div className="section-head">
                  <span>{row.company}</span>
                  <select
                    aria-label={'Status for ' + row.company + ' ' + row.role}
                    disabled={busy}
                    value={row.status}
                    onChange={(event) => {
                      const nextStatus = event.target.value;
                      void perform(async () => {
                        await api(
                          '/applications/' + row.id + '/status',
                          'PATCH',
                          {
                            status: nextStatus,
                            revision: row.revision,
                          },
                        );
                        await load();
                      });
                    }}
                  >
                    {statuses.map((status) => (
                      <option key={status}>{status}</option>
                    ))}
                  </select>
                </div>

                <h3>{row.role}</h3>
                <p>{row.location || 'Location not specified'}</p>

                <details>
                  <summary>Details</summary>
                  <p className="preserve">{row.requirements}</p>
                  <p>{row.notes}</p>

                  <button
                    className="secondary"
                    disabled={busy}
                    onClick={() =>
                      void perform(async () => {
                        await abandon();
                        setEditing(row);
                        setValues(
                          Object.fromEntries(
                            Object.entries(row).filter(
                              ([key]) =>
                                !['id', 'revision', 'created'].includes(key),
                            ),
                          ) as Values,
                        );
                        setDraft({
                          id: row.id,
                          fields: {},
                          values: {},
                          health_score: 0,
                        });
                      })
                    }
                  >
                    Edit details
                  </button>

                  <button
                    className="link"
                    disabled={busy}
                    onClick={() => {
                      if (confirm('Permanently delete this application?')) {
                        void perform(async () => {
                          await api('/applications/' + row.id, 'DELETE');
                          await load();
                        });
                      }
                    }}
                  >
                    Delete
                  </button>
                </details>
              </article>
            ))}

            {!rows.length && (
              <div className="empty">
                <h3>Your next chapter starts here.</h3>
                <p>Add your first posting to build your shortlist.</p>
              </div>
            )}

            <button
              className="secondary"
              onClick={() =>
                void perform(async () => {
                  setInsights(await api('/insights'));
                })
              }
            >
              View my workflow insights
            </button>
            {insights !== null && <pre>{JSON.stringify(insights, null, 2)}</pre>}
          </section>
        </div>
      </main>
    </>
  );
}

createRoot(document.getElementById('root')!).render(<App />);
