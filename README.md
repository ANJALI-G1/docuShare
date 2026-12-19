# DocuShare

**Share a document with a link that stops working when you want it to.**

DocuShare is a small web app. You upload a file, pick how long the link should work, and share it. After that time the link stops working. You can also cancel any link early with one click.


<img width="1671" height="818" alt="image" src="https://github.com/user-attachments/assets/e02c4ac3-70a7-457d-a316-53b2fb095629" />
<img width="1482" height="910" alt="image" src="https://github.com/user-attachments/assets/0dabbf15-e96c-4ab7-bb8b-8c0826003951" />



## Why I built this

When you send a file by email or WhatsApp, or share a public link, the file can be opened by anyone who has the link, for as long as the link exists. You cannot take it back, and you cannot see who still has access.

DocuShare fixes that:

- every link has an expiry time that you choose
- you can see all the links you shared in one place
- you can cancel a link whenever you want, and it stops working immediately

## Features

- Upload a file by dragging it in or choosing it from your computer
- Progress bar while the file uploads
- Choose how long the link works: 15 minutes, 1 hour, 6 hours, 24 hours or 7 days
- Copy the link with one click
- A list of every shared link, showing whether it is Active, Expired or Revoked, with a countdown bar
- Revoke (cancel) a link, with a confirmation step so you don't click it by accident
- Only safe file types are allowed (PDF, Word, Excel, text, PNG, JPG), up to 25 MB

## How it works

**When you upload a file**

1. You choose a file and an expiry time in the web page.
2. The page asks the backend for permission to upload.
3. The file goes straight into private cloud storage. Nobody can open it directly.
4. The backend saves a record: which file, when the link expires, and whether it has been cancelled.
5. You get a short link like `https://.../d/x7Kp9aQ_2w`.

**When someone opens your link**

1. The backend looks up the link in the database.
2. If the link is expired or cancelled, the visitor sees a "link no longer available" page.
3. If the link is still valid, the visitor is sent to the file through a special address that works for only a few seconds, so it can't be reused or passed around.

**Why cancelling works instantly:** every visit goes through step 1 above, so cancelling a link just means changing one value in the database. The next visit sees it and is blocked.

## Built with

| Part | What I used | What it does here |
|---|---|---|
| Web page | HTML, CSS, JavaScript | The upload form, the link list and the countdown bars |
| Backend | Python (two small functions) | Creates links, lists them, cancels them and checks them on every visit |
| File storage | Amazon S3 | Keeps the uploaded files private |
| Hosting | Amazon CloudFront | Serves the web page over HTTPS |
| API | Amazon API Gateway | The web address the page talks to |
| Database | Amazon DynamoDB | Remembers each link and its expiry |

## Project structure

```
index.html          the whole web page (HTML, CSS and JavaScript in one file)
lambda/
  upload_url.py     gives the page permission to upload a file
  links.py          creates, lists, cancels and opens links
docs/
  DocuShare_Project_Summary.pdf   one-page summary of the project
README.md
LICENSE
```

## Try the web page locally

The page needs the backend to work, so you can only see the full app with your own backend deployed. To look at the page itself:

1. Download or clone this repository.
2. In the project folder, run `python -m http.server 8000`.
3. Open `http://localhost:8000` in your browser.

Don't open `index.html` by double-clicking it. Browsers treat that differently and will block the requests to the backend (this is the CORS problem described below).

## Problems I ran into and how I fixed them

| Problem | What was wrong | Fix |
|---|---|---|
| **CORS error on every request** | A page opened from a file on your computer sends its origin as `null`, and the API did not accept that | Serve the page from a real address: a local server first, then CloudFront |
| **Uploads blocked by the browser** | The upload address used the wrong form of the storage address, which redirects, and browsers refuse to follow redirects here | Use the storage service's regional address when creating the upload form |
| **Backend function would not start** | The function's entry-point name in the settings did not match the name in my code | Set the handler to `lambda_function.handler` |
| **Cancelling a link could not be instant** | A signed address cannot be cancelled once it is created | Put a database check in front of it, and make the signed address last only a few seconds |
| **"Access denied" on the website** | I had typed `/index.html` in a field meant for a folder, and the bucket had no rule letting CloudFront read it | Cleared that field, set `index.html` as the default page and added the access rule |

## What I learned

- What CORS is and how to debug it by reading the browser console and testing requests directly
- How to let a browser upload straight to storage without exposing the storage
- Why a link that can be revoked needs a database behind it
- How to read an error message carefully instead of guessing
- How the pieces of a serverless app (page, API, functions, database, storage) fit together

## Small glossary

| Word | Meaning |
|---|---|
| **Serverless** | You write the code, and the cloud runs it only when needed, so there is no server to look after |
| **CORS** | A browser safety rule that decides which websites may talk to which servers |
| **Presigned URL** | A web address with a built-in signature that gives temporary permission to upload or download one file |
| **Revoke** | Cancel a link so it stops working |
| **TTL (time to live)** | A setting that deletes old records automatically after a set time |

## Ideas for the future

- Login, so each person sees only their own links
- Password-protected links
- A limit on how many times a link can be opened
- A "download count" on each link

## Author

Anjali Gupta

## License

MIT. See the [LICENSE](LICENSE) file.
