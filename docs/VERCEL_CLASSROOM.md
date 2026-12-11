# Private WellNexa Vercel classroom

Deploy this branch as a Preview only. Configure the classroom feature flag, upstream classroom access credential, and separate signing key as server-side secrets scoped to this exact Preview branch. Never configure them for production or expose them as browser variables.

Open the private, expiring launch link in each browser profile before choosing Patient or Doctor. For a link valid across two days, open the full launch link again if an 8-hour classroom session expires. Complete both role workflows using synthetic records only. Real patient and clinician accounts stay on the normal production site; this preview has no Admin or mail access. Use sample images under 4 MB to stay within the Preview gateway's payload limit.
