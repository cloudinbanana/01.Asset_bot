import os
import sys
import glob
import datetime
import pandas as pd
import anthropic
import wechat_notify

def get_latest_excel(data_dir):
    files = glob.glob(os.path.join(data_dir, "*_assets_by_market_cap.xlsx"))
    if not files:
        return None
    # Sort by filename (date) descending
    files.sort(reverse=True)
    return files[0]

def analyze_with_claude(excel_path):
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("No ANTHROPIC_API_KEY found, skipping analysis.")
        return None

    try:
        df = pd.read_excel(excel_path)
        # Get top 20 for analysis
        top20 = df.head(20).to_markdown(index=False)
        
        prompt = f"""
        Here is the latest Global Asset Market Cap Top 20 list (Date: {datetime.date.today()}):
        
        {top20}
        
        Please analyze the market trends based on this data. Focus on:
        1. Notable changes in rankings compared to typical stable states (if you have general knowledge).
        2. Sector performance (Tech vs Energy vs Others).
        3. Any significant price changes (if available in the data).
        
        Keep the analysis concise (under 200 words) and suitable for a daily financial briefing. 
        Output in Chinese.
        """

        client = anthropic.Anthropic(api_key=api_key)
        message = client.messages.create(
            model="claude-3-5-sonnet-20240620",
            max_tokens=1000,
            temperature=0.5,
            system="You are a professional financial analyst assistant.",
            messages=[
                {"role": "user", "content": prompt}
            ]
        )
        
        return message.content[0].text
        
    except Exception as e:
        print(f"Error during Claude analysis: {e}")
        return None

def main():
    root = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(root, "data")
    
    latest_excel = get_latest_excel(data_dir)
    if not latest_excel:
        print("No Excel file found to analyze.")
        return

    print(f"Analyzing {latest_excel}...")
    analysis = analyze_with_claude(latest_excel)
    
    if analysis:
        print("Analysis generated. Sending to WeChat...")
        # Format the message
        msg = f"**🤖 Claude 市场分析**\n\n{analysis}"
        
        # Resolve webhook
        webhook = wechat_notify._resolve_webhook()
        if webhook:
            wechat_notify._send_markdown(msg, webhook)
            print("Analysis sent successfully.")
        else:
            print("No WeChat webhook configured.")
    else:
        print("No analysis generated.")

if __name__ == "__main__":
    main()
