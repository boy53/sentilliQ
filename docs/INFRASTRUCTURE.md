# Infrastructure and operating costs

The repository has a Render Python web service blueprint with PostgreSQL and a Netlify
static frontend configuration. Local operation uses Python, Node, model artifacts,
PostgreSQL and local media storage. FFprobe is recommended for video metadata.
The current Render blueprint uses a liveness probe and a free database plan and defines
no durable attachment volume for generated media. Validate model memory on bounded CPU
concurrency and persist media and backups in a separate storage tier before customer use.

Illustrative single-environment public hosting cost benchmark from Render is $25/month
for 1 CPU and 2 GB RAM and $20/month for the 1 GB standard CPU PostgreSQL plan at the
listed tier. A second equivalent Web/DB environment gives a $90/month subtotal. At
$85/month for a 2 CPU, 4 GB API instance the comparable application and database subtotal
is $105/month per environment. These are list-price examples. No observed experiment
demonstrated capacity on those instance sizes. [Render pricing](https://render.com/pricing)

Add worker compute, licensed data/API charges, durable media and backup GB-months, egress,
monitoring, domain and support. Model inference cost depends on request count, CPU time and
concurrency. A simple costing scenario is 20 investigations/day and 2 hours/week operator
support. Apply actual cloud usage and loaded rates during staging. There are no committed
infrastructure prices or verified total delivery costs in this audit.
