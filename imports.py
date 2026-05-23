import os
from dotenv import load_dotenv


load_dotenv()
company = os.getenv("COMPANY")
admin_user = os.getenv("ADMIN_USER", "")
admin_password = os.getenv("ADMIN_PASSWORD", "")
operator_user = os.getenv("OPERATOR_USER", "")
operator_password = os.getenv("OPERATOR_PASSWORD", "")