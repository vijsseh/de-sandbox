export function sparkUiUrl(username?: string): string {
  return username
    ? `https://jupyter.dataengineerlab.online/user/${encodeURIComponent(username)}/proxy/4040/jobs/`
    : "about:blank";
}
