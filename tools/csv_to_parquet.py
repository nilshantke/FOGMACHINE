import polars as pl
import glob
import os
import argparse
from tqdm import tqdm

def main():
    parser = argparse.ArgumentParser(description="Convert CSV files to Parquet using Polars.")
    parser.add_argument("input_dir", help="Directory containing CSV files")
    parser.add_argument("--output_dir", help="Directory to store Parquet files (default: <input_dir>/parquet)")
    parser.add_argument("--pattern", default="*.csv", help="File pattern to match (default: *.csv)")
    args = parser.parse_args()

    output_dir = args.output_dir or os.path.join(args.input_dir, "bin")
    os.makedirs(output_dir, exist_ok=True)

    # Find all CSV files matching the pattern
    csv_files = glob.glob(os.path.join(args.input_dir, args.pattern))
    
    print(f"🔍 Found {len(csv_files)} CSV files in '{args.input_dir}' matching pattern '{args.pattern}'")
    print(f"📁 Output directory: '{output_dir}'")
    
    if len(csv_files) == 0:
        print("❌ No CSV files found. Exiting.")
        return
    
    print("\n🚀 Starting conversion...")
    
    # Track conversion statistics
    total_input_size = 0
    total_output_size = 0
    successful_conversions = 0
    failed_conversions = 0

    # Convert files with progress bar
    for csv_file in tqdm(csv_files, desc="Converting files", unit="file"):
        try:
            # Get input file size
            input_size = os.path.getsize(csv_file)
            total_input_size += input_size
            
            # Read CSV and convert to Parquet
            df = pl.read_csv(csv_file)
            base_name = os.path.splitext(os.path.basename(csv_file))[0]
            parquet_file = os.path.join(output_dir, f"{base_name}.parquet")
            df.write_parquet(parquet_file)
            
            # Get output file size
            output_size = os.path.getsize(parquet_file)
            total_output_size += output_size
            
            # Calculate compression ratio
            compression_ratio = (1 - output_size / input_size) * 100 if input_size > 0 else 0
            
            tqdm.write(f"✅ {os.path.basename(csv_file)} -> {os.path.basename(parquet_file)} "
                      f"({input_size/1024/1024:.1f}MB -> {output_size/1024/1024:.1f}MB, "
                      f"{compression_ratio:.1f}% compression)")
            
            successful_conversions += 1
            
        except Exception as e:
            tqdm.write(f"❌ Failed to convert {os.path.basename(csv_file)}: {str(e)}")
            failed_conversions += 1
    
    # Print summary statistics
    print(f"\n📊 Conversion Summary:")
    print(f"   ✅ Successful: {successful_conversions}")
    print(f"   ❌ Failed: {failed_conversions}")
    print(f"   📏 Total input size: {total_input_size/1024/1024:.1f} MB")
    print(f"   📦 Total output size: {total_output_size/1024/1024:.1f} MB")
    
    if total_input_size > 0:
        overall_compression = (1 - total_output_size / total_input_size) * 100
        print(f"   🗜️ Overall compression: {overall_compression:.1f}%")
    
    print("✨ Conversion complete!")

if __name__ == "__main__":
    main()
