import os

BASE_DIR = os.path.dirname(__file__)
DB_PATH = os.path.join(BASE_DIR, "catalog.db")

# --- Authentication & Secrets ---
AUTH_DB_PATH = os.path.join(BASE_DIR, "auth.db")
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")
JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "fallback-secret-key-change-in-env")
JWT_ALGORITHM = "HS256"
JWT_EXPIRATION_HOURS = 9

# 1. Dual Excel File Paths
EXCEL_FILE_A = os.path.join(BASE_DIR, "Design Detail & Ana_v4(fixed_totalwt_sqlquery).xlsx")
EXCEL_FILE_B = os.path.join(BASE_DIR, "Design Rm Detail_v3.xlsx")

# --- Image Folder Paths (Keep your actual paths) ---
PRIMARY_IMG_DIR = r"\\192.168.6.152\ignetmain\F-Drive\Individuals\SALES-MKTG\500x500"
FALLBACK_IMG_DIR = r"\\192.168.6.55\mwpict\LD"
CAD_IMG_DIR = r"\\192.168.6.152\cad-srv\DXF-JPG\CAD-JPG"
IMAGE_CACHE_DIR = os.path.join(BASE_DIR, ".cache_images")
BIODATA_EXCEL_DIR = r"\\192.168.6.152\ignetmain\G-Drive\EMR-TOTAL-WT-BD\TOTAL WT B D"
BIODATA_CACHE_DIR = os.path.join(BASE_DIR, ".cache_biodata")

# --- AI Visual & Semantic Search (SigLIP 2 + FAISS) ---
EMBEDDINGS_DB_PATH = os.path.join(BASE_DIR, "embeddings.db")
FAISS_INDEX_PATH = os.path.join(BASE_DIR, "embeddings.faiss")
SIGLIP_MODEL_NAME = "./hf_model_cache/models--google--siglip2-so400m-patch14-384/snapshots/e8e487298228002f3d8a82e0cd5c8ea9c567f57f"
HF_CACHE_DIR = os.path.join(BASE_DIR, "hf_model_cache")

# 2. File A Column Definitions (Master Styles)
COL_STYLE = "Dmcd"              # Col A: Unique Style Number
COL_CTG_DESC = "DmctgDesc"      # Col C: Main Category
COL_SAL_CTG1 = "SalctgDesc"     # Col E: Sales Category 1
COL_SAL_CTG2 = "SalctgDesc2"    # Col G: Sales Category 2
COL_SET_CD = "SetCd"            # Col H: Set Code
COL_BRAND = "Brand"             # Col M: Brand
COL_TONE = "Tone"               # Col Q: Tone
COL_CUSTOMER = "Customer"       # Col N: Customer
COL_DATE = "DmCreatedDt"        # Col I: Creation Date
COL_METAL = "Dmkt"              # Col J: Metal Karat (14K, 18K, S925)
COL_COLOR = "DmCol"             # Col K: Metal Color (R, W, Y)
COL_TOTAL_WT = "Totalwt"        # Col L: Total Weight (g)
COL_CON_BY_DESC = "ConByDesc"
COL_CON_BY_DESC1 = "ConByDesc1"
COL_CREAT_BY_DESC = "CreatByDesc"
COL_CREAT_BY_DESC1 = "CreatByDesc1"
COL_WET_BY_DESC = "WetByDesc"
COL_WET_BY_DESC1 = "WetByDesc1"
COL_SIZE = "DefultSz"       # Col D: Size
COL_WAX_WT = "WaxWt"         # Col M: Legacy Wax Weight
COL_A_WXT = "AWxt"           # Col AE: AWxt
COL_M_WXT = "MWxt"           # Col AF: MWxt
# 3. File B Column Definitions (Raw Materials / Stones)
COL_RM_DSG = "Dsg"              # Col A: Style Number
COL_RM_CTG = "Ctg"              # Col B: RM Category (D, C, X)
COL_RM_SUBCTG = "SubCtgDesc"     
COL_RM_LN1 = "Ln1"              # Col E: Sieve Size 1
COL_RM_LN2 = "Ln2"              # Col F: Sieve Size 2
COL_RM_QTY = "RmQty"            # Col G: Stone Quantity
COL_RM_WT = "RmWt"              # Col H: Stone Carat Weight